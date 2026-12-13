from pathlib import Path
from PIL import Image,ImageOps,ImageDraw
root=Path(__file__).resolve().parents[1]/'tmp/pdfs'
pages=sorted(root.glob('guide-*.png'))
for start in range(0,len(pages),4):
    sheet=Image.new('RGB',(1240,1760),'#ccd4da')
    for i,path in enumerate(pages[start:start+4]):
        im=Image.open(path).convert('RGB');im.thumbnail((610,850))
        sheet.paste(im,((i%2)*620+5,(i//2)*880+24))
        ImageDraw.Draw(sheet).text(((i%2)*620+10,(i//2)*880+6),path.stem,fill='black')
    sheet.save(root/f'contact-{start//4+1}.png')
