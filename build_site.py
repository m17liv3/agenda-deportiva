#!/usr/bin/env python3
"""Construye la versión pública de la agenda para un alojamiento estático."""
import argparse, datetime as dt, json, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("demo","live"),required=True)
    parser.add_argument("--output",type=Path,default=ROOT/"public")
    args=parser.parse_args()
    output=args.output.resolve()
    if output==ROOT or output in ROOT.parents:
        parser.error("Indica una carpeta de salida separada")
    if args.mode=="live" and os.getenv("EPG_AUTHORIZED","").lower()!="true":
        parser.error("Activa EPG_AUTHORIZED=true solo cuando hayas comprobado los permisos de reutilización de los datos.")
    # El directorio de compilación nuevo nunca sustituye el sitio publicado
    # hasta que GitHub Actions complete el despliegue correctamente.
    output.mkdir(parents=True,exist_ok=True)
    html=(ROOT/"index.html").read_text(encoding="utf-8")
    if args.mode=="demo":
        target='const demoMode=location.protocol==="file:"||new URLSearchParams(location.search).get("demo")==="1";'
        if target not in html:
            raise RuntimeError("No se encontró el interruptor de demostración")
        html=html.replace(target,"const demoMode=true;")
        (output/"agenda.json").unlink(missing_ok=True)
    else:
        cmd=[sys.executable,str(ROOT/"update_agenda.py"),"--authorized","--output",str(output/"agenda.json")]
        source=os.getenv("EPG_URL","").strip()
        if source: cmd.extend(["--url",source])
        subprocess.run(cmd,check=True)
        p=output/"agenda.json"
        data=json.loads(p.read_text(encoding="utf-8"))
        # Restringir la publicación a la información requerida: emisiones
        # deportivas no marcadas como extras ni reposiciones, aún vigentes.
        now=dt.datetime.now(dt.timezone.utc)
        data["events"]=[e for e in data["events"] if not e["extra"] and not e["repeat"] and dt.datetime.fromisoformat(e["end"])>now]
        if not data["events"]:
            raise RuntimeError("La fuente no proporcionó emisiones pendientes; no se publicará una agenda vacía.")
        p.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    (output/"index.html").write_text(html,encoding="utf-8")
    print("Sitio generado:",args.mode,output)
if __name__=="__main__":main()
