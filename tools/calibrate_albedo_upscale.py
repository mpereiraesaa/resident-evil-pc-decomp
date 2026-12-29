"""Constrain GAN upscaling to an already-approved opaque albedo's Lab palette.

Reference is the complete generated base-color tile, never a lit photo crop.
Retain output spatial detail while restoring means and reducing only excess
channel variance. No inference, resize, pixel borrowing, or light generation.
"""
from pathlib import Path
import argparse,json,hashlib
import numpy as np
from PIL import Image
from skimage.color import rgb2lab,lab2rgb

def load(path):
 with Image.open(path)as im:
  if 'A'in im.getbands()and np.asarray(im.getchannel('A')).min()!=255:raise ValueError('Only opaque albedo inputs supported')
  if im.width*im.height>4096*4096:raise ValueError('Over room-texture pixel limit')
  return np.asarray(im.convert('RGB'),dtype=np.float32)/255

def calibrate(reference,upscaled,out):
 if out.exists()or out.resolve()in(reference.resolve(),upscaled.resolve()):raise ValueError('Fresh separate candidate output required')
 a,b=load(reference),load(upscaled)
 if a.shape[0]*b.shape[1]!=b.shape[0]*a.shape[1]or b.shape[0]<a.shape[0]:raise ValueError('Matching aspect and nondecreasing dimensions required')
 target,detail=rgb2lab(a),rgb2lab(b)
 mean_a,std_a=target.mean((0,1),dtype=np.float64),target.std((0,1),dtype=np.float64);mean_b,std_b=detail.mean((0,1),dtype=np.float64),detail.std((0,1),dtype=np.float64)
 gain=np.minimum(1,std_a/np.maximum(std_b,1e-6))
 detail=(detail-mean_b)*gain+mean_a
 detail[:,:,0]=np.clip(detail[:,:,0],0,100)
 rgb=np.clip(lab2rgb(detail),0,1);pixels=(rgb*255+0.5).astype(np.uint8)
 out.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(pixels).save(out,optimize=True)
 final=rgb2lab(pixels.astype(np.float32)/255)
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
 report=dict(scope='Private photometric calibration only; physical material/native approval remains open',reference_sha256=sha(reference),upscale_sha256=sha(upscaled),output_sha256=sha(out),output_size=[pixels.shape[1],pixels.shape[0]],reference_Lab_mean=mean_a.tolist(),reference_Lab_std=std_a.tolist(),upscale_Lab_mean=mean_b.tolist(),upscale_Lab_std=std_b.tolist(),channel_gain=gain.tolist(),final_Lab_mean=final.mean((0,1),dtype=np.float64).tolist(),final_Lab_std=final.std((0,1),dtype=np.float64).tolist(),implementation_sha256=sha(Path(__file__)))
 out.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('reference',type=Path);p.add_argument('upscaled',type=Path);p.add_argument('out',type=Path);a=p.parse_args();calibrate(a.reference,a.upscaled,a.out)
