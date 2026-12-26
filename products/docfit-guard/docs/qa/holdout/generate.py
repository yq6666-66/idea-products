from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path
import json, random, hashlib
import numpy as np
P=Path(__file__).parent
# Original synthetic text, never a real certificate/ID; use Noto for Chinese and DejaVu/Liberation for English.
zh='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
en='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
mono='/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
serif='/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf'
if not Path(serif).exists(): serif=en
samples=[
 ('虚构材料甲',zh,34,'clean','png'),('测试编号甲七',zh,32,'clean','jpg'),('练习文本乙',zh,29,'noise','png'),('演示日期三月',zh,25,'noise','jpg'),
 ('资料复核完成',zh,22,'mild','jpg'),('虚拟记录丙',zh,36,'rotate6','jpg'),('练习文字丁',zh,18,'lowcontrast','png'),('小字挑战戊',zh,13,'blur','jpg'),
 ('TEST-0725',mono,36,'clean','jpg'),('BATCH-00419',en,30,'noise','png'),('SAMPLE 2026',serif,28,'clean','jpg'),('DEMO-00801',mono,24,'mild','jpg'),
 ('O0I1-00079',mono,24,'noise','png'),('TRIAL-AZ72',serif,32,'rotate8','jpg'),('004805',mono,18,'lowcontrast','jpg'),('TINY-A39',en,11,'blur','jpg'),
 ('虚构A-028',zh,33,'clean','png'),('演示B-019',zh,25,'noise','jpg'),('测试C-0007',zh,20,'mild','png'),('模拟D-081',zh,15,'blur','jpg')]
rng=np.random.default_rng(893721); manifest=[]
for idx,(value,font,s,kind,ext) in enumerate(samples,1):
 w,h=1200,850
 # subdued fake form, unrelated decoration gives honest JPEG compression pressure.
 bg=np.full((h,w,3),248,np.float32)
 strength={'clean':1.5,'noise':8,'mild':4,'rotate6':2,'rotate8':2,'lowcontrast':5,'blur':5}[kind]
 bg+=rng.normal(0,strength,(h,w,1))
 im=Image.fromarray(np.clip(bg,0,255).astype('uint8'),'RGB'); d=ImageDraw.Draw(im)
 d.rectangle((30,30,w-30,h-30),outline='#89919a',width=3)
 title=ImageFont.truetype(en,34)
 d.text((70,65),'SYNTHETIC TEST ONLY • NOT A DOCUMENT',font=title,fill='#45546b')
 d.line((70,125,w-70,125),fill='#b1b9c1',width=2)
 d.text((75,180),'Fixture %02d | synthetic reference'%idx,font=ImageFont.truetype(en,24),fill='#454c59')
 d.rectangle((70,245,w-70,510),outline='#b9c2cc',width=2)
 d.text((90,265),'Expected text region below:',font=ImageFont.truetype(en,25),fill='#606c7a')
 textfont=ImageFont.truetype(font,s,index=2 if font.endswith('.ttc') else 0)
 xy=(170+(idx%4)*47,355+(idx%3)*18)
 color='#55585b' if kind=='lowcontrast' else '#172229'
 d.text(xy,value,font=textfont,fill=color)
 box=d.textbbox(xy,value,font=textfont)
 # ROI should bound test region plus moderate margin; no other words.
 m=max(9,round(s*.45)); x0,y0,x1,y1=box; box=(x0-m,y0-m,x1+m,y1+m)
 d.text((70,550),'Original, generated from known fictional text. No personal data.',font=ImageFont.truetype(en,20),fill='#5f6d7c')
 for z in range(4): d.line((70,610+z*35,w-70,610+z*35),fill='#d1d5da',width=1)
 if kind=='blur': im=im.filter(ImageFilter.GaussianBlur(radius=1.4))
 if kind=='mild': im=im.filter(ImageFilter.GaussianBlur(radius=.6))
 path=P/f'holdout-{idx:02}.{ext}'
 exif=None
 if kind=='rotate6':
  im=im.transpose(Image.Transpose.ROTATE_90); exif=Image.Exif();exif[274]=6
 elif kind=='rotate8':
  im=im.transpose(Image.Transpose.ROTATE_270);exif=Image.Exif();exif[274]=8
 opts={} if ext=='png' else {'quality':92}
 if exif:opts['exif']=exif
 im.save(path,**opts)
 manifest.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'expected':value,'lang':'chi_sim+eng' if font==zh else 'eng','kind':kind,'source_oriented_px':[w,h],'region_xyxy':list(box),'region_normalized':[box[0]/w,box[1]/h,box[2]/w,box[3]/h],'bytes':path.stat().st_size,'maxBytes':200000,'constructed_font_px':s})
(P/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print('Generated:',len(manifest));print('Manifest SHA256:',hashlib.sha256((P/'manifest.json').read_bytes()).hexdigest());print('Sizes',min(x['bytes'] for x in manifest),max(x['bytes'] for x in manifest));print('Chinese/mixed',sum(x['lang']=='chi_sim+eng' for x in manifest))
