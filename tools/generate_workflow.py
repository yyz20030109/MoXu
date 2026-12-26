"""Render the README walkthrough from the bundled, fictional demo only.

Run python tools/generate_workflow.py at the repository root after installing
the regular MoXu dependencies. This is a process diagram, not a UI recording.
"""
from copy import deepcopy
import json
from math import cos, sin, pi
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter
from generate_demo import Page, logo, GREEN, DARK, INK, BOLD, SANS, WHITE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import layout

ASSETS = ROOT / 'assets'
DEST = ROOT / 'docs' / 'workflow.gif'
W, H = 1080, 790
Y, PH = 133, 626
CENTER = (272, 808)
SURFACE = '#EDF4F5'
MUTED, AQUA = '#486677', '#2ADAB1'
EDGE, AMBER = '#00796A', '#C26104'
LANCZOS = Image.Resampling.LANCZOS


def raster(p):
    """Render the diagram typography with the same fonts on every platform."""
    p.c.showPage()
    with pdfium.PdfDocument(p.finish()) as doc:
        page = doc[0]
        pixels = page.render(scale=2)
        ink = pixels.to_pil().convert('RGB')
        pixels.close()
        page.close()
    return ink.resize((ink.width//2,ink.height//2),LANCZOS)


def base(step, left, right, title, detail):
    p = Page((W,H),'MOXU workflow demo')
    p.box(0,0,W,H,SURFACE)
    for i in range(12,W,18):
        for j in range(94,H,18):
            p.box(i,j,1.4,1.4,'#D3E2E7')
    p.box(0,0,W,79,DARK)
    p.c.saveState()
    p.c.translate(39,H-56)
    p.c.scale(1.5,1.5)
    logo(p,0,H-22)
    p.c.restoreState()
    p.label(83,40,'MOXU',20,BOLD,WHITE)
    p.label(83,55,'WORKFLOW DEMO',9,BOLD,'#95D7CC')
    p.line([(198,22),(198,58)],'#386171',1)
    p.label(226,48,title,23,BOLD,WHITE)
    p.label(895,46,detail,15,BOLD,'#B5E8DE','right')
    for i in range(4):
        p.box(917+i*31,36,25,6,AQUA if i<step else '#426270',radius=3)
    for x,(label,value) in zip((43,583),(left,right)):
        p.label(x,113,label,16,BOLD,INK)
        p.label(x+452,113,value,14,BOLD,MUTED,'right')
    return raster(p)


def paper(image):
    return image.convert('RGB').resize((round(image.width*PH/image.height),PH), LANCZOS)


def shadow(img,box,depth=6):
    mask = Image.new('L',img.size,0)
    ImageDraw.Draw(mask).rectangle(box,45)
    mask = mask.filter(ImageFilter.GaussianBlur(depth))
    img.paste('#264D60', (0,0,W,H), mask)


def place(img, src, side):
    x = CENTER[side] - src.width//2
    shadow(img,(x-2,Y+4,x+src.width+1,Y+PH+5))
    img.paste(src,(x,Y))


def rect(src, side, box):
    _, x,y,r,b = box
    dx = CENTER[side]-src.width//2
    return (dx+round(x*src.width),Y+round(y*PH),dx+round(r*src.width),Y+round(b*PH))


def mark(img, box, color=EDGE, tint=25, grips=True):
    d = ImageDraw.Draw(img,'RGBA')
    x,y,r,b = box
    if tint:
        rgba = tuple(bytes.fromhex(color[1:]))+(tint,)
        d.rectangle(box,fill=rgba)
    d.rectangle(box,outline=color,width=3)
    if grips:
        for u in (x,r):
            for v in (y,b):
                d.rounded_rectangle((u-4,v-4,u+4,v+4),2,fill=WHITE,outline=color,width=2)


def icon(img, center, kind='arrow', color=EDGE):
    x, y = center
    d = ImageDraw.Draw(img)
    d.ellipse((x-20,y-20,x+20,y+20),fill=color)
    if kind=='arrow':
        d.line((x-9,y,x+9,y),fill=WHITE,width=3)
        d.line([(x+2,y-7),(x+9,y),(x+2,y+7)],fill=WHITE,width=3)
    if kind=='check':
        d.line([(x-9,y),(x-3,y+6),(x+10,y-7)],fill=WHITE,width=4)
    if kind=='warning':
        d.line((x,y-10,x,y+1),fill=WHITE,width=4)
        d.ellipse((x-2,y+6,x+2,y+10),fill=WHITE)


def process(tmp):
    """Use the production extract / compose / render path, including edge review."""
    template = ASSETS/'demo.pdf'
    profile = layout.validate_profile(json.loads((ASSETS/'demo.json').read_text(encoding='utf-8')),
                                      layout.validate_pdf(template))
    scans, outputs = {}, {}
    with ZipFile(ASSETS/'demo.zip') as z:
        for number in (1,2,3):
            sid = f'{number:08d}'
            folder = tmp/sid
            folder.mkdir()
            sides = []
            for n in (1,2):
                name = f'{sid}_{n}.png'
                path = folder/name
                path.write_bytes(z.read(name))
                sides.append(path)
                with Image.open(path) as src:
                    scans[number,n] = src.convert('RGB')
            spec = deepcopy(profile)
            _, alerts = layout.extract(spec,*sides,folder)
            assert set(alerts)=={1:set(),2:{'R05'},3:{'R08'}}[number], alerts
            if number == 3:
                # Widen the local example's crop, then rerun the actual check.
                field = next(f for f in spec['fields'] if f['tag']=='R08')
                field['source'][1] -= 12/scans[3,2].width
                _, rechecked = layout.extract(spec,*sides,folder)
                assert not rechecked
            dest = folder/f'{sid}.pdf'
            layout.compose(sid,folder,template,dest,spec)
            outputs[number] = [paper(layout.render(dest, n, 1400)) for n in (1,2)]
    with Image.open(tmp/'00000001'/'R07.png') as src:
        graph = src.convert('RGB')
    return scans, outputs, paper(layout.render(template,1,1400)), profile['fields'], graph


def notice(done):
    p = Page((444,148),'MOXU edge review')
    p.box(0,0,444,148,WHITE)
    color = GREEN if done else AMBER
    p.label(27,42,'Selection adjusted' if done else 'Check the left edge',23,BOLD,INK)
    p.label(27,74,'The full stroke is inside the box.' if done else
            'Ink touches the selection border.',17,SANS,MUTED)
    p.box(27,98,151,28,'#DEF5ED' if done else '#FFF0DC',radius=6)
    p.label(102,117,'EDGE CLEAR' if done else 'REVIEW NEEDED',13,BOLD,color,'center')
    return raster(p)


def frames(tmp):
    scans, outputs, blank, fields, graph = process(tmp)
    front, back = paper(scans[1,1]), paper(scans[3,2])
    result, reverse = outputs[1]
    assert blank.size == result.size
    answer = rect(front,0,fields[6]['source'])
    target = rect(result,1,fields[6]['target'])
    left = ('Source scan','00000001_1.png')
    first = base(1,left,('Blank template','demo.pdf'),'Select the handwritten answer','01   /   Select')
    place(first,front,0)
    place(first,blank,1)
    icon(first,(540,550))
    intro = first.copy()
    mark(intro,answer)
    mark(intro,target,tint=9)
    yield intro, 900
    # Outline the other six front-side answers with a brief stagger.
    more = intro.copy()
    for field in fields[:6]:
        mark(more,rect(front,0,field['source']),tint=18,grips=False)
        yield more.copy(),100
    yield more,360

    second = base(2,left,('PDF preview','00000001.pdf'),'Place each answer on the page','02   /   Map')
    place(second,front,0)
    place(second,blank,1)
    mark(second,answer)
    mark(second,target,tint=10)
    # One large crop moves to its target with its aspect ratio unchanged.
    for i in range(16):
        t = (1-cos(pi*i/15))/2
        x,y,r,b = (round(a+(z-a)*t) for a,z in zip(answer,target))
        shift = round(138*sin(t*pi))
        y -= shift
        b -= shift
        fly = second.copy()
        tw,th = r-x,b-y
        scale = min((tw-10)/graph.width,(th-10)/graph.height)
        sample = graph.resize((round(graph.width*scale),round(graph.height*scale)),LANCZOS)
        shadow(fly,(x,y+6,r,b+6),9)
        ImageDraw.Draw(fly).rectangle((x,y,r,b),fill=WHITE)
        fly.paste(sample,((x+r-sample.width)//2,(y+b-sample.height)//2))
        mark(fly,(x,y,r,b),tint=0)
        yield fly,70
    second.paste(result.crop((0,PH//2,result.width,PH)),(CENTER[1]-result.width//2,Y+PH//2))
    # Show the actual page after placement, with the overlay removed.
    icon(second,(540,550),'check')
    complete = second.copy()
    complete.paste(result,(CENTER[1]-result.width//2,Y))
    for field in fields[:6]:
        box = rect(result,1,field['target'])
        second.paste(complete.crop(box),box)
        yield second.copy(),90
    yield complete,950

    # Compare the exact Q08 source region against a detail view of its edge.
    third = base(3,('Source scan','00000003_2.png'),('Answer 08','Detail view'),
                 'Review ink near the border','03   /   Review')
    place(third,back,0)
    detail = scans[3,2].crop((45,380,625,984)).resize((444,462),LANCZOS)
    panel = Image.new('RGB',(444,PH),WHITE)
    panel.paste(detail,(0,0))
    place(third,panel,1)
    notices = [notice(False),notice(True)]
    leftedge = fields[7]['source']
    for i in range(10):
        t = (1-cos(pi*i/9))/2
        checked = i==9
        color = GREEN if checked else AMBER
        review = third.copy()
        box = list(leftedge)
        box[1] -= 12*t/scans[3,2].width
        mark(review,rect(back,0,box),color)
        x = 586+round((95-12*t-45)*444/580)
        y = Y+round((432-380)*462/604)
        d = ImageDraw.Draw(review,'RGBA')
        d.rectangle((x,y,1029,Y+461),tuple(bytes.fromhex(color[1:]))+(17,))
        d.line([(x,Y+461),(x,y),(1029,y)],fill=color,width=3)
        d.rectangle((x-5,y-5,x+5,y+5),fill=WHITE,outline=color,width=3)
        review.paste(notices[int(checked)],(586,Y+478))
        d.line((607,Y+473,1009,Y+473),fill='#D0E2E5',width=1)
        icon(review,(540,360),'check' if checked else 'warning',color)
        yield review, (1490 if i==0 else 960 if checked else 80)

    last = base(4,('00000001.pdf','Page 1 of 2'),('00000001.pdf','Page 2 of 2'),
                'Export one PDF per student','04   /   Export')
    place(last,result,0)
    place(last,reverse,1)
    icon(last,(540,445),'check')
    yield last,2300


def generate():
    with TemporaryDirectory(prefix='moxu-workflow-') as folder:
        illustrations, durations = [], []
        for frame, duration in frames(Path(folder)):
            illustrations.append(frame)
            durations.append(duration)
    # A shared palette keeps fine print stable and lets GIF compress only
    # the changed regions. No animated dithering or machine-local fonts.
    palette_sample = Image.new('RGB',(W,4*H))
    for j, index in enumerate((0,15,-11,-1)):
        palette_sample.paste(illustrations[index],(0,j*H))
    palette = palette_sample.quantize(colors=176,method=Image.Quantize.MEDIANCUT)
    images = [f.quantize(palette=palette,dither=Image.Dither.NONE) for f in illustrations]
    DEST.parent.mkdir(exist_ok=True)
    images[0].save(DEST,save_all=True,append_images=images[1:],loop=0,
                   optimize=False,disposal=1,duration=durations)


if __name__ == '__main__':
    generate()
