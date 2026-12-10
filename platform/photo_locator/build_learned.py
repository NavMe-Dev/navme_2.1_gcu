"""Build an optional learned index offline; no visitor photos are used for training.

Example: python build_learned.py --reference-index old.npz --assets /tour/assets
         --weights-dir /official/xfeat/weights --output gcu-live.npz
"""
import argparse
import json
import tempfile
import zipfile
from pathlib import Path
import cv2
import numpy as np


def package_arrays(directory, output, weights):
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix('.partial')
    try:
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for name in ['descriptors.npy','points.npy','offsets.npy','refs.npy','building.npy','method.npy']:
                archive.write(directory/name, name)
            for name in ['xfeat.pt','xfeat-lighterglue.pt']:
                archive.write(weights/name, name)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def build(reference_index, assets, weights, output):
    import torch
    from vendor.xfeat.xfeat import XFeat
    torch.set_num_threads(2)
    cv2.setNumThreads(2)
    with np.load(reference_index, allow_pickle=False) as source:
        refs=json.loads(str(source['refs']));building=str(source['building'])
    extractor=XFeat(weights=str(weights/'xfeat.pt'),top_k=1024)
    with tempfile.TemporaryDirectory(prefix='navme-live-index-') as temp:
        directory=Path(temp);offsets=[0]
        with (directory/'descriptors.bin').open('wb') as ds, (directory/'points.bin').open('wb') as ps:
            for i,ref in enumerate(refs):
                image=cv2.imread(str(assets/'tiles'/f"{int(ref['display_id']):03d}"/'1'/f"{ref['face']}0_0.webp"))
                if image is None: raise ValueError(f"Missing panorama {ref['display_id']} {ref['face']}")
                if image.shape[:2] != (512,512): raise ValueError('Reference cube faces must be 512 by 512')
                data=extractor.detectAndCompute(image)[0]
                desc=data['descriptors'].numpy();points=data['keypoints'].numpy()
                ds.write(desc.astype(np.float16).tobytes());ps.write(points.astype(np.float32).tobytes())
                offsets.append(offsets[-1]+len(desc))
                if (i+1)%500==0: print(f'Indexed {i+1}/{len(refs)} faces',flush=True)
        for name,dtype,width in [('descriptors',np.float16,64),('points',np.float32,2)]:
            raw=np.memmap(directory/(name+'.bin'),mode='r',dtype=dtype,shape=(offsets[-1],width))
            arr=np.lib.format.open_memmap(directory/(name+'.npy'),mode='w+',dtype=dtype,shape=raw.shape)
            for i in range(0,len(raw),16384):arr[i:i+16384]=raw[i:i+16384]
            arr.flush();del arr,raw
        for name,value in [('offsets',offsets),('refs',json.dumps(refs)),('building',building),('method','xfeat')]:
            np.save(directory/(name+'.npy'),np.array(value))
        package_arrays(directory,output,weights)


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    for arg in ['reference-index','assets','weights-dir','output']:p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();build(a.reference_index,a.assets,a.weights_dir,a.output)
