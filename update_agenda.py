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
    # Prioriza el deporte explícito de XMLTV frente a palabras ambiguas
    # del título (por ejemplo, Basketball Champions League).
    patterns=[
      ("Fútbol americano",r"futbol americano|american football|\bnfl\b"),
      ("Baloncesto",r"baloncesto|basketball|\bnba\b|euroliga|euroleague|eurocup|liga endesa|\blf endesa\b"),
      ("Fútbol",r"futbol sala|futsal|football / soccer|\bfutbol\b|\blaliga\b|champions league|premier league|serie a|bundesliga|europa league"),
      ("Motor",r"motor sport|motociclismo|automovilismo|motogp|formula [123]|\bf1\b|rally|superbike"),
      ("Tenis",r"tenis|tennis|wimbledon|roland garros|\batp\b|\bwta\b"),
      ("Balonmano",r"balonmano|handball|asobal"),
      ("Ciclismo",r"ciclismo|cycling|tour de france"),
      ("Rugby",r"rugby"),
      ("Golf",r"\bgolf\b"),
      ("Combate",r"boxeo|boxing|\bmma\b|\bufc\b|lucha libre"),
      ("Esquí",r"esqui|skiing|snowboard"),
      ("Pádel",r"padel"),
      ("Voleibol",r"voleibol|volleyball"),
      ("Hockey",r"hockey"),
      ("Atletismo",r"atletismo|athletics"),
      ("Natación",r"natacion|swimming"),
    ]
    for source in (sub+" "+" ".join(cats),title):
        for k,pattern in patterns:
            if re.search(pattern,norm(source)): return k
    if re.search(r"sports|deportes|deporte",norm(sub+" "+" ".join(cats))): return "Otros"
    return None

def split_title(title):
    title=re.sub(r"^(?:DIRECTO\s*[:·-]?\s*)","",title,flags=re.I)
    title=re.sub(r"\s+T(?:\d{2,4})(?:/\d{2})?(?:\s*E\d+)?","",title,flags=re.I)
    if " · " in title:
        left,right=title.split(" · ",1)
        # El título de los partidos puede ir antes o después del separador.
        # NBA/NFL también separan los equipos con @.
        match_pattern=r"\s(?:-|–|—|@|vs\.?)\s"
        stage_pattern=r"^(?:jornada \d+|partido \d+)\s*:\s*"
        if re.search(match_pattern,left,re.I) and (
            re.match(r"^(?:jornada|partido|final|semifinal|cuartos|fase|diciembre|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|t\. regular|play in)\b",norm(left))
            or not re.search(match_pattern,right,re.I)
            or re.search(r"\b(?:copa|torneo|championship|mundial|trofeo)\b",norm(right))
        ):
            return re.sub(stage_pattern,"",left,flags=re.I),right
        if re.search(r"\b(jornada|partido|final|semifinal|cuartos|temporada|t\. regular)\b",norm(right)) or re.search(match_pattern,right,re.I):
            return re.sub(stage_pattern,"",right,flags=re.I),left
        if re.search(match_pattern,left,re.I): return re.sub(stage_pattern,"",left,flags=re.I),right
        if right: return right,left
    return re.sub(r"^Jornada \d+\s*:\s*","",title,flags=re.I),""

# Una emisión no marcada como directo NO se da por válida solo por su horario.
# Permitimos únicamente directo indicado o encuentro ligado a una previa en
# directo del mismo canal, o a la misma emisión simultánea en otro canal.
REPEAT_WORDS=re.compile(r"\b(?:repeticion|redifusion|diferido|reposicion|replay|recorded|retro|clasicos historicos)\b")
EXTRA_WORDS=re.compile(r"\b(?:programa(?: de)? deportes|resumen(?:es)?|previa(?:s)?|postpartido|post partido|documental|informativo|highlights|entrevista|reportaje|tertulia|magacin|magazine|top (?:gols|goles)|los mejores goles|lo mejor de|eurofighters live|good morning football|nfl total access|nfl fantasy live|the insiders|zona dazn|el dia despues|el tercer tiempo|fiebre maldini|rueda de prensa|conecta con|flash deportivo)\b")
PREVIEW_WORDS=re.compile(r"\bprevia(?:s)?\b")
def key_text(x):
    x=norm(x)
    x=re.sub(r"\(\s*(?:vo|v\.o\.)\s*\)","",x)
    x=re.sub(r"\b(?:rc|cf|fc|cd|ca|ud|sd)\b","",x)
    return re.sub(r"[^\w]+"," ",x).strip()
def event_key(e):
    competition=re.sub(r"\b(?:previa(?:s)?(?: de)?|resumen(?:es)?(?: de)?)\b","",norm(e["competition"])).strip()
    # La jornada evita confundir dos encuentros de los mismos equipos.
    round_match=re.search(r"\b(?:jornada|partido|round|fecha)\s*\d+\b",norm(e["_raw"]))
    return (e["sport"],key_text(e["title"]),key_text(competition),
            round_match.group() if round_match else "")
def is_fixture(e):
    return bool(re.search(r"\s(?:-|–|—|@|vs\.?)\s",e["title"],re.I))
def is_actual(e):
    return not e["repeat"] and not e["extra"]
def keep_live_events(rows,now,day0,dayend):
    groups=defaultdict(list)
    for e in rows:
        groups[event_key(e)].append(e)
    result=[]
    for group in groups.values():
        group.sort(key=lambda e:e["_start"])
        candidates=[e for e in group if is_actual(e)]
        # Prueba de previa: mismo partido/competición y canal, con continuidad
        # de parrilla. Se limita a encuentros identificables, no a programas genéricos.
        previews=[e for e in group if e["_preview"] and e["direct"] and not e["repeat"]]
        for e in candidates:
            e["_evidence"]=e["direct"] or (is_fixture(e) and any(
                p["channels"]==e["channels"] and
                0 <= (e["_start"]-p["_start"]).total_seconds() <= 3600 and
                abs((e["_start"]-p["_end"]).total_seconds())<=600
                for p in previews))
        # La primera emisión avalada es la referencia; las demás son
        # simultáneas solo si empiezan con una diferencia máxima de 15 min.
        # Una redifusión puede conservar incluso la palabra DIRECTO.
        accepted=[]
        for e in candidates:
            if not e["_evidence"]: continue
            t=e["_start"]
            fixture=is_fixture(e)
            same=[x for x in accepted if abs((t-x["_start"]).total_seconds())<=900]
            if same: continue
            # Para partidos con jornada, el identificador es único en la
            # semana. En otros casos, no se presupone que una sesión genérica
            # al día siguiente sea la misma competición o encuentro.
            if any((fixture and event_key(e)[3]) or
                   (t-x["_start"]).total_seconds() < (36*3600 if fixture else 12*3600)
                   for x in accepted): continue
            # También invalida una emisión marcada en directo si el mismo
            # encuentro de esa jornada ya se emitió íntegro con anterioridad.
            if fixture and event_key(e)[3] and any(
                    x["_end"]<=t and (t-x["_start"]).total_seconds()>3600
                    and (x["_end"]-x["_start"]).total_seconds()>=45*60
                    for x in candidates if x is not e): continue
            accepted.append(e)
        for anchor in accepted:
            t=anchor["_start"]
            simultaneous=[e for e in candidates if abs((e["_start"]-t).total_seconds())<=900]
            # No publicamos emisiones ya terminadas ni fuera de siete días.
            available=[e for e in simultaneous if e["_end"]>now]
            if not available or not (day0<=t.date()<dayend or t<now<anchor["_end"]): continue
            names=sorted({ch for e in available for ch in e["channels"]})
            event={k:v for k,v in anchor.items() if not k.startswith("_")}
            event["channels"]=names
            event["end"]=max(e["end"] for e in available)
            event["direct"]=any(e["direct"] for e in available)
            result.append(event)
    return sorted(result,key=lambda e:e["start"])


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
        if not day0-dt.timedelta(days=7)<=start.date()<dayend: p.clear(); continue
        if end<=start: p.clear(); continue
        title=field(p,"title"); sub=field(p,"sub-title"); cats=[clean(n.text) for n in p.findall("category")]
        sport=category(sub,cats,title)
        sport_cat=any("sport" in norm(c) for c in cats) or norm(sub).startswith("deportes")
        if not title or not sport or not sport_cat: p.clear(); continue
        # El título de dobleM es más fiable que la descripción genérica.
        label=norm(title+" "+sub)
        direct=bool(p.find("live") is not None or re.search(r"\b(?:en directo|directo)\b",label))
        repeat=bool(p.find("previously-shown") is not None or REPEAT_WORDS.search(label))
        extra=bool(any("magazin" in norm(c) or "documentary" in norm(c) for c in cats) or EXTRA_WORDS.search(label))
        preview=bool(PREVIEW_WORDS.search(label))
        event,competition=split_title(title)
        if not event or len(event)<3: p.clear(); continue
        name=re.sub(r"\s+(?:HD|UHD|FHD|SD)$","",ch,flags=re.I)
        found.append(dict(title=event,competition=competition,sport=sport,start=start.isoformat(),end=end.isoformat(),channels=[name],direct=direct,repeat=repeat,extra=extra,
                          _preview=preview,_raw=title,_start=start,_end=end))
        p.clear()
    result=keep_live_events(found,now,day0,dayend)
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
