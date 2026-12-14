#!/usr/bin/env python3
"""Render the operator Markdown into a paginated, illustrated PDF."""
import argparse,re,textwrap,html
from pathlib import Path
from markdown_it import MarkdownIt
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Preformatted,Image,Table,TableStyle,KeepTogether
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
p=argparse.ArgumentParser();p.add_argument('markdown',type=Path);p.add_argument('pdf',type=Path);a=p.parse_args()
styles=getSampleStyleSheet();pink=colors.HexColor('#e3bcd8');plum=colors.HexColor('#60374f')
styles['BodyText'].fontSize=9;styles['BodyText'].leading=13;styles['BodyText'].spaceAfter=6
for n in ['Title','Heading1','Heading2','Heading3']:
 styles[n].textColor=plum;styles[n].keepWithNext=True
styles.add(ParagraphStyle('CodeBlock',fontName='Courier',fontSize=7.1,leading=9,backColor=colors.HexColor('#faf0f7'),borderPadding=7,spaceBefore=5,spaceAfter=9))
styles.add(ParagraphStyle('Cell',parent=styles['BodyText'],fontSize=8,leading=10,spaceAfter=0))
tokens=MarkdownIt('commonmark').enable('table').parse(a.markdown.read_text());story=[];i=0;liststack=[]
def inline(t):
 out=''
 for x in t.children or []:
  if x.type=='text':out+=html.escape(x.content)
  elif x.type=='code_inline':out+='<font name="Courier">'+html.escape(x.content)+'</font>'
  elif x.type=='strong_open':out+='<b>'
  elif x.type=='strong_close':out+='</b>'
  elif x.type=='em_open':out+='<i>'
  elif x.type=='em_close':out+='</i>'
  elif x.type in ('softbreak','hardbreak'):out+='<br/>'
  elif x.type=='link_open':out+='<link href="'+html.escape(x.attrGet('href') or '',quote=True)+'">'
  elif x.type=='link_close':out+='</link>'
 return out
while i<len(tokens):
 t=tokens[i]
 if t.type=='heading_open':
  level=int(t.tag[1]);story.append(Paragraph(inline(tokens[i+1]),styles['Title' if level==1 else 'Heading'+str(min(level-1,3))]));i+=3;continue
 if t.type=='paragraph_open':
  v=tokens[i+1];imgs=[x for x in v.children or [] if x.type=='image']
  if imgs:
   for x in imgs:
    path=a.markdown.parent/(x.attrGet('src') or '');im=Image(str(path));scale=min(1,(470 if im.imageWidth>im.imageHeight*2 else 230)/im.imageWidth,(190 if im.imageWidth>im.imageHeight*2 else 220)/im.imageHeight);im.drawWidth=im.imageWidth*scale;im.drawHeight=im.imageHeight*scale;story.extend([im,Spacer(1,6)])
  else:
   bullet=None
   if liststack:bullet=str(liststack[-1])+'.' if isinstance(liststack[-1],int) else '\u2022'
   story.append(Paragraph(inline(v),styles['BodyText'],bulletText=bullet))
  i+=3;continue
 if t.type in ('fence','code_block'):
  lines=[]
  for line in t.content.rstrip().splitlines():lines.extend(textwrap.wrap(line,width=100,replace_whitespace=False,drop_whitespace=False,break_long_words=True,break_on_hyphens=False) or [''])
  story.append(Preformatted('\n'.join(lines),styles['CodeBlock']));i+=1;continue
 if t.type=='ordered_list_open':liststack.append(int(t.attrGet('start') or 1))
 elif t.type=='bullet_list_open':liststack.append('*')
 elif t.type=='list_item_close' and liststack and isinstance(liststack[-1],int):liststack[-1]+=1
 elif t.type in ('ordered_list_close','bullet_list_close') and liststack:liststack.pop()
 elif t.type=='table_open':
  rows=[];row=[];i+=1
  while i<len(tokens) and tokens[i].type!='table_close':
   q=tokens[i]
   if q.type=='tr_open':row=[]
   elif q.type=='inline':row.append(Paragraph(inline(q),styles['Cell']))
   elif q.type=='tr_close':rows.append(row)
   i+=1
  width=468;n=len(rows[0]);head=rows[0][0].getPlainText();widths=[width/n]*n
  if n==5 and head=='Stock firmware':widths=[145,85,63,65,110]
  elif n==5 and head=='Receiving stock firmware':widths=[145,85,74,74,90]
  elif n==4 and head=='Gate':widths=[120,140,95,113]
  table=Table(rows,colWidths=widths,repeatRows=1,hAlign='LEFT')
  table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),pink),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#d4bdcc')),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]));story.extend([table,Spacer(1,10)])
 i+=1
a.pdf.parent.mkdir(parents=True,exist_ok=True)
def page(c,d):
 c.saveState();c.setStrokeColor(pink);c.line(60,42,552,42);c.setFont('Helvetica',8);c.setFillColor(plum);c.drawString(60,29,'PromiscUwU | Operator and lab guide');c.drawRightString(552,29,str(d.page));c.restoreState()
SimpleDocTemplate(str(a.pdf),pagesize=letter,rightMargin=72,leftMargin=72,topMargin=48,bottomMargin=58,title='PromiscUwU operator and lab guide',author='Kevin Finisterre').build(story,onFirstPage=page,onLaterPages=page)
print(a.pdf)
