#!/usr/bin/env python3
"""Registra una publicación real de agenda sin guardar contenido de la EPG en Git."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

def aware_date(value):
    parsed=dt.datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Fecha sin zona horaria")
    return parsed.isoformat()

def inspect(path):
    agenda=json.loads(path.read_text(encoding="utf-8"))
    events=agenda.get("events")
    if agenda.get("schema")!=1 or not isinstance(events,list) or not events:
        raise ValueError("No hay una agenda real válida para registrar")
    date=aware_date(agenda["updatedAt"])
    canonical=json.dumps(events,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    return {"actualizacion_epg":date,"emisiones":len(events),"huella_sha256":hashlib.sha256(canonical).hexdigest()}

def record(metadata,path):
    date=aware_date(metadata["actualizacion_epg"])
    count=metadata["emisiones"]
    digest=metadata["huella_sha256"]
    if type(count) is not int or count<1 or not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise ValueError("Metadatos no válidos")
    run=os.getenv("GITHUB_RUN_ID","")
    if run and not run.isdigit(): raise ValueError("Identificador de ejecución no válido")
    status={
        "estado":"publicacion_correcta",
        "actualizacion_epg":date,
        "registro_utc":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "emisiones":count,
        "huella_sha256":digest,
    }
    if run: status["ejecucion_github"]=run
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(status,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return status

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("inspect");p.add_argument("agenda",type=Path)
    p=sub.add_parser("record");p.add_argument("--output",type=Path,default=Path("estado-agenda.json"))
    args=parser.parse_args()
    if args.action=="inspect":
        status=inspect(args.agenda)
        text=json.dumps(status,separators=(",",":"),ensure_ascii=True)
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as o:o.write("status="+text+"\n")
        print(text)
    else:
        status=record(json.loads(os.environ["PUBLICATION_STATUS"]),args.output)
        print(f"Registro generado: {args.output} ({status['emisiones']} emisiones)")
if __name__=="__main__":main()
