"""Photo-to-scan matching with learned features and geometric verification.

This estimates a reference scan, not a six-degree-of-freedom device pose.
The optional index and checkpoints are prepared offline, never from user URLs.
"""
import json
import threading
from pathlib import Path
import cv2
import numpy as np


def geometric_support(a, b, query_size, reference_size=(512, 512)):
    if len(a) < 8:
        return 0, 0.0, False
    _, mask = cv2.findHomography(a, b, cv2.USAC_MAGSAC, 3.0, maxIters=10000, confidence=.999)
    if mask is None:
        return 0, 0.0, False
    keep = mask.ravel().astype(bool)
    count = int(keep.sum())
    # Repeated blinds/tiles must not pass on a line or a tiny patch alone.
    spread = all(cv2.contourArea(cv2.convexHull(points[keep])) / (size[0]*size[1]) >= .015
                 for points, size in ((a, query_size), (b, reference_size))) if count >= 4 else False
    return count, count / len(a), spread


def select_location(candidates, building):
    viable = [c for c in candidates if c['inliers'] >= 24 and c['ratio'] >= .35 and c['spread']]
    viable.sort(key=lambda c: c['inliers'], reverse=True)
    if not viable:
        return {'success': False, 'building': building,
                'message': 'No reliable match yet. Include the room entrance or a distinctive wall and try again.'}
    best = viable[0]
    for other in viable[1:]:
        a, b = best['reference'], other['reference']
        distance = sum((a[k]-b[k])**2 for k in ('x','y','z'))**.5
        if (distance > 4 or abs(a['z']-b['z']) > 1.5) and best['inliers'] < other['inliers']*1.4:
            return {'success': False, 'building': building,
                    'message': 'This photo matches more than one location. Turn toward a doorway or sign and retry.'}
    return {**best['reference'], 'success': True, 'building': building, 'estimated': True,
            'method': 'xfeat-geometric', 'inliers': best['inliers'],
            'confidence': min(.99, best['inliers']/80)}


class LearnedLocator:
    needs_color = True
    def __init__(self, directory, campus):
        import torch
        from vendor.xfeat.xfeat import XFeat
        from vendor.xfeat.lighterglue import LighterGlue
        self.torch = torch
        torch.set_num_threads(2)
        directory = Path(directory)
        ready = json.loads((directory/'ready.json').read_text())
        if ready['building'] != campus or ready.get('method') != 'xfeat':
            raise ValueError('Wrong learned index')
        for name in ('xfeat.pt', 'xfeat-lighterglue.pt'):
            if not (directory/name).is_file(): raise ValueError('Prepare learned checkpoints before starting')
        self.building = campus
        self.extractor = XFeat(weights=str(directory/'xfeat.pt'), top_k=1024)
        self.extractor.lighterglue = LighterGlue(weights=str(directory/'xfeat-lighterglue.pt'))
        self.extractor.kornia_available = True
        self.refs = json.loads(str(np.load(directory/'refs.npy', allow_pickle=False)))
        self.offsets = np.load(directory/'offsets.npy', allow_pickle=False)
        self.desc = np.load(directory/'descriptors.npy', mmap_mode='r', allow_pickle=False)
        self.points = np.load(directory/'points.npy', mmap_mode='r', allow_pickle=False)
        self.owners = np.load(directory/'owners.npy', allow_pickle=False)
        self.coarse = np.load(directory/'coarse.npy', allow_pickle=False)
        self.search = cv2.FlannBasedMatcher(dict(algorithm=1, trees=1), dict(checks=96))
        self.search.add([self.coarse]); self.search.train()
        self.lock = threading.Lock()

    def match(self, image):
        from shared import release_pages
        try:
            return self._match(image)
        finally:
            release_pages(self.desc); release_pages(self.points)

    def _match(self, image):
        h, w = image.shape[:2]
        if max(h,w) > 800:
            image = cv2.resize(image, (round(w*800/max(h,w)), round(h*800/max(h,w))))
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        query = self.extractor.detectAndCompute(image)[0]
        query['image_size'] = (image.shape[1], image.shape[0])
        if len(query['descriptors']) < 40:
            return {'success':False, 'building':self.building,
                    'message':'Include a distinctive wall, doorway or sign and try again.'}
        votes = {}
        for matches in self.search.knnMatch(query['descriptors'].numpy(), k=4):
            for m in matches:
                ref = int(self.owners[m.trainIdx])
                votes[ref] = votes.get(ref,0) + max(0,1-m.distance*m.distance/2)**8
        shortlist = sorted(votes, key=votes.get, reverse=True)[:64]
        rough = []
        for ref in shortlist:
            data = self.reference(ref)
            i,j = self.extractor.match(query['descriptors'], data['descriptors'], min_cossim=.8)
            a,b = query['keypoints'][i].numpy(), data['keypoints'][j].numpy()
            score,_,spread = geometric_support(a,b,query['image_size'])
            rough.append((score if spread else 0, ref))
        # Expensive verification is bounded; no campus-wide image decoding at request time.
        candidates = []
        for _,ref in sorted(rough, reverse=True)[:12]:
            a,b,_ = self.extractor.match_lighterglue(query,self.reference(ref),min_conf=.2)
            score,ratio,spread = geometric_support(a,b,query['image_size'])
            candidates.append(dict(reference=self.refs[ref],inliers=score,ratio=ratio,spread=spread))
        return select_location(candidates,self.building)

    def reference(self, ref):
        start,end = self.offsets[ref:ref+2]
        return {'descriptors': self.torch.from_numpy(np.array(self.desc[start:end],dtype=np.float32)),
                'keypoints': self.torch.from_numpy(np.array(self.points[start:end])), 'image_size':(512,512)}
