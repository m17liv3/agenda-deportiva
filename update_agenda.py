#!/usr/bin/env python3
"""Genera una cartelera compacta desde una fuente XMLTV autorizada."""
import argparse, datetime as dt, gzip, json, os, re, sys, tempfile, unicodedata, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import defaultdict
BASE=Path(__file__).resolve().parent
TZ=ZoneInfo("Europe/Madrid")
FEED="https://raw.githubusercontent.com/davidmuma/EPG_dobleM/master/guiatv.xml.gz"
MAX_DOWNLOAD=40*1024*1024
MAX_XML=250*1024*1024
SPORT_CHANNEL=re.compile(r"^(?:DAZN|M\+ (?:Deportes|Baloncesto|Liga|LaLiga|Vamos|Golf|Wimbledon|Ellas|F[uú]tbol|Tennis|Tenis)|Movistar Plus|Eurosport|Teledeporte|Esport 3|Esport3|GOL(?: Play| TV)?|LaLiga TV|LALIGA|NBA TV|NFL Network|Real Madrid TV|Barça One|MMA TV|MyPadel|Tennis Channel|Primera Federaci[oó]n \(DAZN\)|La 1(?: HD)?$|La 2(?: HD)?$|Antena 3(?: HD)?$|Cuatro(?: HD)?$|Telecinco(?: HD)?$|laSexta(?: HD)?$)",re.I)
def norm(s):
    return ''.join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
def clean(s):
    return re.sub(r"\s+"," ",re.sub(r"\[/?(?:COLOR|B|I)(?: [^\]]+)?\]","",s or "",flags=re.I)).strip()
def field(p,tag):
    a=p.findall(tag)
    return clean(next((x.text for x in a if x.get("lang")=="en" and x.text),None) or next((x.text for x in a if x.get("lang")=="es" and x.text),None) or next((x.text for x in a if x.text),""))
def stamp(s):
    if not s: raise ValueError("Sin fecha")
    if len(s.strip()) == 14: return dt.datetime.strptime(s.strip(),"%Y%m%d%H%M%S").replace(tzinfo=TZ)
    return dt.datetime.strptime(s.strip(),"%Y%m%d%H%M%S %z").astimezone(TZ)
def category(sub,cats,title):
    s=norm(' '.join([sub,*cats,title]))
    for k,pattern in [
      ("Fútbol americano",r"futbol americano|american football|\bnfl\b"),
      ("Fútbol",r"futbol sala|futsal|football / soccer|\bfutbol\b|\blaliga\b|champions league|premier league|serie a|bundesliga|europa league"),
      ("Baloncesto",r"baloncesto|basketball|\bnba\b|euroliga|euroleague|eurocup|liga endesa"),
      ("Motor",r"motor sport|motociclismo|automovilismo|motogp|formula [123]|\bf1\b|rally|superbike"),
      ("Tenis",r"tenis|tennis|wimbledon|roland garros|\batp\b|\bwta\b"),
      ("Balonmano",r"balonmano|handball|asobal"),
      ("Ciclismo",r"ciclismo|cycling|tour de france"),
      ("Rugby",r"rugby"),
      ("Fútbol americano",r"futbol americano|american football|\bnfl\b"),
      ("Golf",r"\bgolf\b"),
      ("Combate",r"boxeo|boxing|\bmma\b|\bufc\b|lucha libre"),
      ("Otros",r"sports|deportes|deporte|atletismo|hockey|natacion|padel|voleibol")]:
        if re.search(pattern,s): return k
    return None

def split_title(title):
    title=re.sub(r"^(?:DIRECTO\s*[:·-]?\s*)","",title,flags=re.I)
    title=re.sub(r"\s+T(?:\d{2,4})(?:/\d{2})?(?:\s*E\d+)?","",title,flags=re.I)
    if " · " in title:
        left,right=title.split(" · ",1)
        if re.search(r"\b(jornada|partido|final|semifinal|cuartos|temporada|t\. regular)\b",norm(right)) or " - " in right:
            return re.sub(r"^(?:Jornada \d+|T\. Regular|Partido \d+)\s*:\s*","",right,flags=re.I),left
        if " - " in left: return re.sub(r"^Jornada \d+\s*:\s*","",left,flags=re.I),right
        if right: return right,left
    return re.sub(r"^Jornada \d+\s*:\s*","",title,flags=re.I),""

def parse_xml(path, now=None):
    now=(now or dt.datetime.now(TZ)).astimezone(TZ)
    day0=now.date(); dayend=day0+dt.timedelta(days=7)
    found=[]; channels=set()
    opener=gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path,"rb") as stream:
      # Evita expansión desmedida y DTDs: XMLTV normal puede tener declaración DOCTYPE sin entidades.
      class Bounded:
        def __init__(self,f): self.f=f; self.total=0; self.tail=b""
        def read(self,n=-1):
          b=self.f.read(n); self.total+=len(b)
          if self.total>MAX_XML: raise ValueError("XML descomprimido demasiado grande")
          probe=(self.tail+b).upper()
          if b"<!ENTITY" in probe: raise ValueError("Entidades XML no permitidas")
          self.tail=probe[-16:]
          return b
      for _,p in ET.iterparse(Bounded(stream),events=("end",)):
        if p.tag=="channel":
          ch=p.get("id","")
          if SPORT_CHANNEL.search(ch) and not re.search(r"\bBAR\b",ch,re.I):
            channels.add(ch)
          p.clear()
        if p.tag!="programme": continue
        ch=p.get("channel","")
        if ch not in channels:
            p.clear(); continue
        try: start=stamp(p.get("start")); end=stamp(p.get("stop"))
        except (ValueError,TypeError): p.clear(); continue
        if not day0<=start.date()<dayend and not (start<now<end and end.date()==day0): p.clear(); continue
        if end<=start: p.clear(); continue
        title=field(p,"title"); sub=field(p,"sub-title"); cats=[clean(n.text) for n in p.findall("category")]
        sport=category(sub,cats,title)
        sport_cat=any("sport" in norm(c) for c in cats) or norm(sub).startswith("deportes")
        if not title or not sport or not sport_cat: p.clear(); continue
        # Programación, no resultados. No se infiere que sea directo por el horario.
        direct=bool(p.find("live") is not None or re.search(r"\b(?:en directo|directo)\b",norm(title+" "+sub)))
        repeat=bool(p.find("previously-shown") is not None or re.search(r"\b(?:repeticion|redifusion|diferido|reposicion)\b",norm(title+" "+sub)))
        extra=bool(any("magazin" in norm(c) or "documentary" in norm(c) for c in cats) or re.search(r"\b(?:programa deportes|resumen(?:es)?|previa|postpartido|documental|informativo|highlights|entrevista|reportaje|tertulia)\b",norm(title+" "+sub)))
        event,competition=split_title(title)
        if not event or len(event)<3: p.clear(); continue
        # La fecha/hora es la del programa de TV, no necesariamente la del inicio del partido.
        name=re.sub(r"\s+(?:HD|UHD|FHD|SD)$","",ch,flags=re.I)
        found.append(dict(title=event,competition=competition,sport=sport,start=start.isoformat(),end=end.isoformat(),channels=[name],direct=direct,repeat=repeat,extra=extra))
        p.clear()
    # Deduplicación exacta de eventos dentro de ventanas de 15 minutos, sin fusionar deportes/previas.
    found.sort(key=lambda e:e["start"])
    buckets=defaultdict(list); result=[]
    for e in found:
        key=(norm(re.sub(r"[^\w]+"," ",e["title"])).strip(),norm(e["competition"]),e["sport"],e["extra"],e["repeat"])
        t=dt.datetime.fromisoformat(e["start"])
        match=next((x for x in reversed(buckets[key]) if abs((t-dt.datetime.fromisoformat(x["start"])).total_seconds())<=900),None)
        if match:
            match["channels"]=sorted(set(match["channels"]+e["channels"]))
            match["direct"]=match["direct"] or e["direct"]
            match["end"]=max(match["end"],e["end"])
        else: buckets[key].append(e); result.append(e)
    return {"schema":1,"updatedAt":now.isoformat(),"source":"EPG dobleM (XMLTV)","timezone":"Europe/Madrid","events":result}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file",type=Path,help="Archivo XMLTV local para pruebas")
    parser.add_argument("--url",default=FEED,help="URL XMLTV autorizada, XML o gzip")
    parser.add_argument("--output",type=Path,default=BASE/"agenda.json")
    parser.add_argument("--authorized",action="store_true",help="Confirma que tienes permiso para el uso automatizado/reutilización de la fuente")
    parser.add_argument("--now",help="Fecha ISO para pruebas")
    a=parser.parse_args()
    if not a.file and not a.authorized: parser.error("Antes de activar la descarga automática confirma los permisos de reutilización y usa --authorized.")
    tmp=None
    try:
        if a.file: path=a.file
        else:
            if not a.url.startswith("https://"): raise ValueError("La fuente debe usar HTTPS")
            req=urllib.request.Request(a.url,headers={"User-Agent":"M17LIV3-Agenda/1.0"})
            with urllib.request.urlopen(req,timeout=60) as r:
                if not r.url.startswith("https://"): raise ValueError("Redirección no segura")
                with tempfile.NamedTemporaryFile(delete=False,suffix=".xml.gz" if a.url.split("?")[0].endswith(".gz") else ".xml") as out:
                    tmp=Path(out.name); n=0
                    while chunk:=r.read(65536):
                        n+=len(chunk)
                        if n>MAX_DOWNLOAD: raise ValueError("Archivo de origen demasiado grande")
                        out.write(chunk)
            path=tmp
        result=parse_xml(path,dt.datetime.fromisoformat(a.now) if a.now else None)
        if not result["events"]: raise ValueError("La guía no incluye eventos utilizables en la ventana actual. Se conserva la última agenda.")
        a.output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=a.output.parent,delete=False) as out:
            json.dump(result,out,ensure_ascii=False,separators=(",",":")); temp=Path(out.name)
        os.replace(temp,a.output)
        print(f'{len(result["events"])} emisiones normalizadas. Guardadas en {a.output}')
    except Exception as e:
        print(f"Error: {e}",file=sys.stderr); return 1
    finally:
        if tmp: tmp.unlink(missing_ok=True)
if __name__=="__main__": sys.exit(main())
