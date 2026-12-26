"""Generate MoXu's two-page fictional workbook, region map and three scan pairs.

Run with Python 3 plus ReportLab, pypdfium2 and Pillow. No input documents,
external fonts, downloaded images or student records are used.
"""
from io import BytesIO
from math import sin, cos, pi
from pathlib import Path
from random import Random
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json

from PIL import Image
import pypdfium2 as pdfium
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

DEST = Path(__file__).resolve().parents[1] / 'assets'
W, H = A4
SW, SH = 1400, 1920
INK, DARK, GREEN = '#102F42', '#082C3C', '#007D70'
TEXT, EDGE, PALE = '#496573', '#BFD5D5', '#E8F7F3'
WHITE, BLACK = '#FFFFFF', '#000000'
SANS, BOLD, ITALIC = 'Helvetica', 'Helvetica-Bold', 'Times-Italic'
ID = (410, 31, 551, 43)
SHORT = ('f (0)', 'f (2)', 'Roots', 'Axis of symmetry', 'Vertex', 'Range')
LONG = ('Sketch the parabola', 'Tangent line', 'Enclosed area')
PROMPTS = ('Show the roots and vertex of the curve.',
           'Find the tangent to the curve at x = 3.',
           'Find the area enclosed by the parabola and the x-axis.')
SOURCE, TARGET = {}, {}
for i in range(6):
    x = 74 + i%3*428
    y = 370 + (i//3)*243
    SOURCE[i+1] = (0, x+14, y+67, x+379, y+190)
    x, y = 36+(i%3)*177.75, 232+(i//3)*91
    TARGET[i+1] = (1, x+12, y+34, x+155.75, y+65)
SOURCE[7] = (0, 95, 1025, 1305, 1735)
SOURCE[8] = (1, 95, 432, 1305, 974)
SOURCE[9] = (1, 95, 1187, 1305, 1729)
TARGET[7] = (1, 54, 470, W-54, 754)
TARGET[8] = (2, 54, 250, W-54, 471)
TARGET[9] = (2, 54, 541, W-54, 762)


class Page:
    """Small drawing helpers in page coordinates with origin at the top left."""
    def __init__(self, size, title):
        self.data = BytesIO()
        self.c = Canvas(self.data, pagesize=size, invariant=1, pageCompression=1)
        self.c.setTitle(title)
        self.c.setAuthor('MOXU')
        self.h = size[1]

    def line(self, coords, color=BLACK, width=1, closed=False, fill=None):
        p = self.c.beginPath()
        p.moveTo(coords[0][0], self.h-coords[0][1])
        for x,y in coords[1:]:
            p.lineTo(x, self.h-y)
        if closed:
            p.close()
        self.c.setLineWidth(width)
        self.c.setLineCap(1)
        self.c.setLineJoin(1)
        if color:
            self.c.setStrokeColor(HexColor(color))
        if fill:
            self.c.setFillColor(HexColor(fill))
        self.c.drawPath(p, stroke=int(bool(color)), fill=int(bool(fill)))

    def box(self, x, y, w, h, fill=None, edge=None, stroke=1, radius=0):
        c = self.c
        if fill:
            c.setFillColor(HexColor(fill))
        if edge:
            c.setStrokeColor(HexColor(edge))
        c.setLineWidth(stroke)
        c.roundRect(x, self.h-y-h, w, h, radius, stroke=int(bool(edge)), fill=int(bool(fill)))

    def label(self, x, y, text, size=10, font=SANS, color=INK, align='left'):
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font, size)
        paint = {'left':self.c.drawString, 'right':self.c.drawRightString,
                 'center':self.c.drawCentredString}[align]
        paint(x, self.h-y, text)

    def finish(self):
        self.c.save()
        return self.data.getvalue()


# Bespoke geometric lettering for 数学基础. All four glyphs are vector paths
# so a PDF renderer never has to locate a Chinese font on the viewer's system.
TITLE = (
    ('7,1 7,13','1,7 13,7','2,2 4,5','12,2 10,5','7,7 4,10 1,12',
     '7,7 11,10','1,15 13,15','6,12 3,18 11,22','11,15 9,19 5,22 1,23',
     '17,1 15,7 13,11','15,7 23,7','21,7 20,13 18,17 15,21 12,23',
     '15,9 16,14 18,18 21,21 23,22'),
    ('4,2 6,5','10,1 12,5','20,1 17,6','2,10 2,7 22,7 22,10',
     '6,11 18,11 12,15 12,21 11,22 8,22','1,16 23,16'),
    ('3,4 21,4','7,1 7,13','17,1 17,13','7,7 17,7','7,10 17,10',
     '1,13 23,13','8,13 5,16 1,18','16,13 19,16 23,18',
     '12,15 12,22','7,18 17,18','3,22 21,22'),
    ('1,4 10,4','6,4 4,10 1,15','4,20 4,11 9,11 9,20 4,20',
     '17,1 17,22','12,4 12,10 22,10 22,4','11,14 11,22 23,22 23,14'),
)


def title(p, x, y):
    for i, char in enumerate(TITLE):
        for stroke in char:
            pairs = [map(int, pair.split(',')) for pair in stroke.split()]
            p.line([(x+36*i+u*1.24, y+v*1.24) for u,v in pairs], WHITE, 2.35)


def logo(p, x, y):
    p.box(x,y,22,22,GREEN,radius=6)
    def block(poly, shade):
        p.line([(x+u,y+v) for u,v in poly], None, closed=True, fill=shade)
    block([(3.8,6.2),(11,3.5),(18.2,6.2),(11,9)], '#8CEACF')
    block([(3.8,7.7),(10.2,10.1),(10.2,18.2),(3.8,15.8)], WHITE)
    block([(11.8,10.1),(18.2,7.7),(18.2,10.5),(11.8,13)], WHITE)
    block([(11.8,14.9),(18.2,12.5),(18.2,15.8),(11.8,18.2)], '#BAF5E2')


def banner(p):
    # Orthographic wireframe landscape clipped to the header.
    p.box(36,65,W-72,110,DARK,radius=9)
    c = p.c
    c.saveState()
    clip = c.beginPath()
    clip.roundRect(36,H-175,W-72,110,9)
    c.clipPath(clip,stroke=0,fill=0)
    def point(a,b):
        return (442+147*a+38*b, 125+22*b-34*cos(3.8*a+1.0*b)+15*sin(3*b+2*a))
    for i in range(27):
        b = i/13-1
        p.line([point(j/60-1,b) for j in range(121)],
               '#177B7C' if i%4 else '#41BAA5', .39 if i%4 else .61)
    for i in range(36):
        a = i/17.5-1
        p.line([point(a,j/40-1) for j in range(81)], '#238886', .4)
    c.restoreState()
    p.label(54,89,'M A T H E M A T I C S     /     0 1',8,BOLD,'#80EBD0')
    title(p,53,101)
    p.label(54,155,'Functions and graphs',14,ITALIC,'#D3E8EE')


def heading(p, page):
    logo(p,36,26)
    p.label(65,42.5,'MOXU',15,BOLD)
    p.line([(126,29),(126,45)],EDGE,.8)
    p.label(138,40.5,'PRACTICE SET',8.5,BOLD,TEXT)
    p.box(210,29,41,16,PALE,radius=4)
    p.label(230.5,40.1,'DEMO',8,BOLD,GREEN,'center')
    if page == 1:
        p.label(392,40.5,'STUDENT ID',8,BOLD,TEXT,'right')
        p.box(402,22,157,30,None,EDGE,.8,5)
    else:
        p.label(W-36,41,'WORKED RESPONSES',8.2,BOLD,TEXT,'right')
    banner(p)
    p.line([(36,794),(W-36,794)],EDGE,.7)
    p.label(36,814,'MOXU     /     DEMONSTRATION SHEET',7.7,BOLD,TEXT)
    p.label(W-36,815,f'0{page}   /   02',10,BOLD,GREEN,'right')


def number(p, x, y, k, light=False):
    p.box(x,y,24,20,PALE if light else GREEN,radius=5)
    p.label(x+12,y+13.6,f'{k:02}',10,BOLD,GREEN if light else WHITE,'center')


def shorts(p):
    p.label(36,211,'Fill in the blanks',16,BOLD)
    p.label(347,210,'USE THE FUNCTION',8,BOLD,TEXT)
    p.label(559,211,'f (x) = x² - 4x + 3',15,ITALIC,GREEN,'right')
    for i, prompt in enumerate(SHORT):
        x,y = 36+(i%3)*177.75,232+(i//3)*91
        p.box(x,y,167.75,80,None,EDGE,.8,6)
        number(p,x+10,y+8,i+1,True)
        p.label(x+43,y+22,prompt,13 if i<2 else 10,ITALIC if i<2 else BOLD)
        p.line([(x+15,y+68),(x+152,y+68)],'#8BBDB6',.75)


def panel(p, k):
    _,x,y,r,b = TARGET[k]
    number(p,36,y-48,k)
    p.label(70,y-33,LONG[k-7],14,BOLD)
    p.label(559,y-34,PROMPTS[k-7],9.4,SANS,TEXT,'right')
    p.box(36,y-15,W-72,b-y+30,None,EDGE,.8,7)
    for x0, direction in ((46,1),(W-46,-1)):
        for y0, sign in ((y-5,1),(b+5,-1)):
            p.line([(x0+direction*9,y0),(x0,y0),(x0,y0+sign*9)],'#80C8BB',.8)
    # Very light dotted rules at the left edge leave an unprinted writing area.
    for i in range(1,8):
        p.line([(42,y+(b-y)*i/8),(45,y+(b-y)*i/8)],EDGE,.5)


def template():
    p = Page(A4, 'MOXU | Mathematics: Functions and graphs')
    heading(p,1)
    shorts(p)
    panel(p,7)
    p.c.showPage()
    heading(p,2)
    panel(p,8)
    panel(p,9)
    p.c.showPage()
    return p.finish()

# Single-line pen alphabet (decimal grid, nominal cap height 10). A four-number
# segment is a quadratic stroke. Each virtual writer has their own small slant.
PEN = {
    '0':(7,'4,0 0,0,0,6 0,11,3,10 7,10,7,4 7,0,4,0'),
    '1':(5,'0,3 3,0 3,10|0,10 5,10'),
    '2':(7,'0,2 3,-2,6,1 8,3,4,6 0,10 7,10'),
    '3':(7,'0,1 3,-1,6,1 7,3,3,5 8,4,6,8 3,12,0,9'),
    '4':(8,'5,0 0,7 8,7|6,3 6,10'),
    '5':(7,'7,0 1,0 0,5 7,2,7,6 7,11,0,10'),
    '6':(7,'6,0 0,2,0,7 0,11,4,10 8,9,6,6 4,4,0,6'),
    '7':(7,'0,1 7,0 2,10|1,5 6,5'),
    '8':(7,'3,5 8,3,6,1 2,-1,1,2 0,4,3,5 9,8,6,10 1,11,0,8 0,6,3,5'),
    '9':(7,'6,4 4,7,1,5 -2,2,3,0 8,-1,6,5 5,9,1,10'),
    'x':(7,'0,4 2,2,4,6 6,11,7,9|7,3 0,10'),
    'y':(7,'0,3 0,14,7,4 6,16,0,13'),
    'V':(9,'0,0 3,10 9,0'),
    'A':(9,'0,10 5,0 9,10|2,6 7,6'),
    'f':(6,'6,1 4,-2,3,3 2,15,0,13|0,5 6,5'),
    'd':(7,'7,0 6,10|6,5 3,2,1,6 -1,11,3,10 5,9,6,7'),
    '(': (4,'4,-1 -3,5,4,12'),
    ')': (4,'0,-1 7,5,0,12'),
    '[': (4,'4,-1 0,-1 0,12 4,12'),
    ']': (4,'0,-1 4,-1 4,12 0,12'),
    '+': (8,'0,5 8,5|4,1 4,9'),
    '-': (7,'0,5 7,5'),
    '=': (8,'0,4 8,4|0,7 8,7'),
    ',': (3,'2,9 1,12 0,13'),
    '.': (1,'1,9 1,10'),
    "'": (2,'2,-1 1,2'),
    '∞': (13,'6,7 1,0,0,6 0,13,6,7 12,0,13,7 12,13,6,7'),
    ' ': (2,''),
    '²':(5,'0,1 3,-2,4,0 5,1,0,5 5,5'),
    '³':(4,'0,0 6,-2,2,2 6,3,1,5'),
    '∫':(6,'6,-1 4,-3,3,1 3,16,0,13'),
}


class Pen:
    def __init__(self, p, student):
        self.p = p
        self.rng = Random(3117+student)
        self.slant = (0, .11, .045, .155)[student]
        self.weight = (0, .084, .078, .09)[student]

    def path(self, pts, width=4):
        self.p.line(pts,BLACK,width)

    def write(self, x, y, text, size, center=False):
        s = size/10
        if center:
            x -= (sum(PEN[ch][0]+2.5 for ch in text)-2.5)*s/2
        for ch in text:
            advance, strokes = PEN[ch]
            wave = self.rng.uniform(-.18,.18)
            width = size*self.weight*self.rng.uniform(.92,1.06)
            def at(u,v):
                return (x+(u+(10-v)*self.slant+self.rng.uniform(-.07,.07))*s,
                        y+(v+wave+self.rng.uniform(-.07,.07))*s)
            for stroke in strokes.split('|') if strokes else ():
                pts = []
                for token in stroke.split():
                    vals = tuple(map(float,token.split(',')))
                    if len(vals)==2:
                        pts.append(at(*vals))
                    else:
                        u, v = pts[-1]
                        a, b = at(*vals[:2])
                        e, f = at(*vals[2:])
                        for j in range(1,14):
                            z = j/13
                            pts.append((u*(1-z)**2+2*a*(1-z)*z+e*z*z,
                                        v*(1-z)**2+2*b*(1-z)*z+f*z*z))
                self.path(pts,width)
            x += s*(advance+2.5)
        return x

    def formula(self, x, y, text, max_size=52, max_width=530):
        length = sum(PEN[ch][0]+2.5 for ch in text)/10
        return self.write(x,y,text,min(max_size,max_width/length))


def chart(pen, x, y, q):
    """Draw x²−4x+3, with tangent or hatched area on the second page."""
    px = x + 725
    py = y + (456 if q==7 else 355)
    ux, uy = 87, (89 if q==7 else 64)
    def xy(t,v):
        return px+t*ux,py-v*uy
    def f(t):
        return (t-1)*(t-3)
    def tick(t,v,tx,ty):
        pen.path([xy(t-tx,v-ty),xy(t+tx,v+ty)],2.7)
    start, top = xy(-.84,0), xy(0,4.81)
    end, bottom = xy(4.95,0), xy(0,-2.07)
    pen.path([start,end],3.3)
    pen.path([bottom,top],3.3)
    pen.path([(end[0]-17,py-8),end,(end[0]-17,py+8)],3.3)
    pen.path([(px-8,top[1]+17),top,(px+8,top[1]+17)],3.3)
    pen.write(end[0]-8,py+14,'x',26)
    pen.write(px-38,top[1]-9,'y',26)
    for i in range(1,5):
        tick(i,0,0,.07)
        if i in (1,3):
            pen.write(px+i*ux+(7 if i==3 else -28),py+16,str(i),24)
    for j in (-1,1,2,3,4):
        tick(0,j,.055,0)
    pen.write(px-30,py-3*uy-11,'3',22)
    pen.write(px-29,py+12,'0',20)
    if q==9:
        for i in range(1,17):
            t = 1+i*2/17
            pen.path([xy(t,0),xy(t,f(t))],2.6)
    path = []
    for i in range(141):
        t = -.295+4.59*i/140
        path.append(xy(t, f(t)+.005*sin(9*t)))
    pen.path(path,5)
    if q == 7:
        for i in range(6):
            pen.path([xy(2,-i/6),xy(2,-(i+.52)/6)],2.6)
        pen.write(*xy(1.18,-1.28),'(2,-1)',29)
        pen.write(*xy(1.12,3.1),'y=f(x)',31)
    elif q == 8:
        pen.path([xy(2.04,-1.92),xy(4.66,3.32)],4.3)
        pen.write(*xy(.88,3.55),'y=2x-6',28)
    else:
        pen.write(*xy(1.71,1.04),'A',34)
    for t in (1,3,2) if q==7 else (1,3):
        u,v = xy(t,f(t))
        pen.path([(u-1,v),(u+1,v)],11)


def worked(pen, q, student):
    _,x,y,r,b = SOURCE[q]
    if student==3 and q==8:
        # A real border-review case: a formula touches the selection edge.
        x -= 31
    if q == 7:
        steps = ((62,'y=x²-4x+3'), (173,'=(x-2)²-1'), (280,'V=(2,-1)'),
                 (424,'y=(x-1)(x-3)'), (539,'x=1,3'))
    elif q == 8:
        steps = ((43,"f'(x)=2x-4"), (146,"f'(3)=2"),
                 (262,'y-0=2(x-3)'), (384,'y=2x-6'))
    else:
        steps = ((39,'f(x)=0'), (129,'x=1,3'), (224,'A=∫ -f(x) dx'))
    for t, text in steps:
        pen.formula(x+34, y+t, text, 51 if q==7 else 46, 540)
    if q==7:
        pen.path([(x+28,y+620),(x+284,y+615),(x+341,y+617)],3.3)
    elif q==8:
        pen.path([(x+32,y+455),(x+300,y+452)],3.2)
    else:
        # Limits for the definite integral and its exact value.
        pen.write(x+181,y+197,'3',19)
        pen.write(x+180,y+288,'1',19)
        pen.write(x+36,y+388,'=',43)
        pen.write(x+117,y+347,'4',42)
        pen.path([(x+103,y+404),(x+174,y+402)],4)
        pen.write(x+119,y+418,'3',42)
    chart(pen,x,y,q)


def scan(student, side):
    p = Page((SW,SH), 'MOXU demonstration source')
    sid = f'{student:08d}'
    pen = Pen(p,student)
    for x in (31,SW-51):
        for y in (32,SH-52):
            p.box(x,y,20,20,BLACK)
    p.label(73,123,'MOXU',50,BOLD,BLACK)
    p.label(258,123,'/    MATH   01',27,BOLD,BLACK)
    p.label(1326,120,'DEMO    /    '+sid,31,BOLD,BLACK,'right')
    p.line([(74,159),(1326,159)],BLACK,3)
    p.label(74,236,'Functions and graphs',42,BOLD,BLACK)
    p.label(1325,236,'f (x) = x² - 4x + 3',43,ITALIC,BLACK,'right')
    if side == 0:
        p.label(74,322,'01 - 06     FILL IN THE BLANKS',23,BOLD,BLACK)
        answers = ('3', '-1', '1,3', 'x=2', '(2,-1)', '[-1,+∞)')
        for q in range(1,7):
            _,x,y,r,b = SOURCE[q]
            p.box(x-14,y-67,r-x+28,b-y+79,None,BLACK,2.2,6)
            p.label(x+6,y-25,f'0{q}    '+SHORT[q-1],26,BOLD,BLACK)
            if student==2 and q==5:
                continue
            fontsize = (66,66,62,63,53,49)[q-1]
            pen.write((x+r)/2, (y+b-fontsize)/2-3, answers[q-1],fontsize,True)
    for q in ((7,) if side==0 else (8,9)):
        _,x,y,r,b = SOURCE[q]
        p.label(74,y-66,f'0{q}     '+LONG[q-7],32,BOLD,BLACK)
        p.label(1326,y-66,PROMPTS[q-7],23,SANS,BLACK,'right')
        p.box(x-21,y-23,r-x+42,b-y+46,None,BLACK,2.4,7)
        worked(pen,q,student)
    p.line([(74,1817),(1326,1817)],BLACK,2)
    p.label(74,1862,'MOXU   /   SYNTHETIC EXAMPLE',20,BOLD,BLACK)
    p.label(1326,1862,f'SIDE    {side+1}   /   2',20,BOLD,BLACK,'right')
    p.c.showPage()
    with pdfium.PdfDocument(p.finish()) as doc:
        page = doc[0]
        bmp = page.render(scale=1,grayscale=True)
        image = bmp.to_pil().point(lambda a: 255 if a>=148 else 0,mode='1')
        bmp.close()
        page.close()
    assert image.mode=='1' and image.size==(SW,SH)
    return image


def normalized(region, w, h):
    n, x, y, r, b = region
    return [n,round(x/w,7),round(y/h,7),round(r/w,7),round(b/h,7)]


def mapping():
    fields = []
    for k in range(1,10):
        label = f'填空题 {k}' if k<=6 else ('解答题 7 · 函数图像','解答题 8 · 切线','解答题 9 · 面积')[k-7]
        fields.append(dict(tag=f'R{k:02}', label=label,
                           source=normalized(SOURCE[k],SW,SH),target=normalized(TARGET[k],W,H)))
    return dict(name='数学 · 基础练习',pages=2,fields=fields,idBox=normalized((1,*ID),W,H))


def generate():
    DEST.mkdir(exist_ok=True)
    (DEST/'demo.pdf').write_bytes(template())
    (DEST/'demo.json').write_text(json.dumps(mapping(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with ZipFile(DEST/'demo.zip','w') as archive:
        for student in (1,2,3):
            for side in (0,1):
                image = scan(student,side)
                buf = BytesIO()
                image.save(buf,'PNG',compress_level=9)
                archive.writestr(ZipInfo(f'{student:08d}_{side+1}.png'),buf.getvalue(),compress_type=ZIP_DEFLATED)


if __name__ == '__main__':
    generate()
