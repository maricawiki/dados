"""Coleta exploratória, sem escrita nas séries homologadas (issue #44)."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
from datetime import datetime, timezone

TABLES = {"DEM-007": 2612, "DEM-008": 2654, "DEM-009": 4412, "DEM-010": 1695}
MUNICIPIO = "3302700"
VARIABLES = {"DEM-007": 218, "DEM-008": 343, "DEM-009": 4993, "DEM-010": 393}

def fetch(url):
    with urlopen(url, timeout=90) as response:
        raw = response.read()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()

def collect(out):
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for code, table in TABLES.items():
        try:
            base = f"https://servicodados.ibge.gov.br/api/v3/agregados/{table}"
            meta, mh = fetch(base + "/metadados")
            periods, ph = fetch(base + "/periodos")
            (out / f"{code}-metadados.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            (out / f"{code}-periodos.json").write_text(json.dumps(periods, ensure_ascii=False, indent=2), encoding="utf-8")
            variables = meta["variaveis"]
            candidates = [v for v in variables if v["id"] == VARIABLES[code] and v["unidade"] in ("Pessoas", "Unidades")]
            if len(candidates) != 1:
                raise ValueError(f"Variável absoluta ambígua: {candidates}")
            variable = candidates[0]["id"]
            categories = []
            for classification in meta["classificacoes"]:
                totals = [c for c in classification["categorias"] if c["nome"].strip().lower() == "total"]
                if len(totals) != 1:
                    raise ValueError(f"Total ambíguo: {classification['nome']}")
                categories.append(f"c{classification['id']}/{totals[0]['id']}")
            url = f"https://apisidra.ibge.gov.br/values/t/{table}/n6/{MUNICIPIO}/v/{variable}/p/all"
            if categories:
                url += "/" + "/".join(categories)
            data, dh = fetch(url)
            if not isinstance(data, list) or len(data) < 2:
                raise ValueError("Resposta sem observações")
            (out / f"{code}-resposta.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            report[code] = {"status": "coletado_para_revisao", "url": url, "sha256_resposta": dh, "sha256_metadados": mh, "sha256_periodos": ph, "linhas": len(data)-1}
        except Exception as exc:
            report[code] = {"status": "falha", "erro": str(exc)}
    (out / "relatorio.json").write_text(json.dumps({"consulta_utc": datetime.now(timezone.utc).isoformat(), "resultados": report}, ensure_ascii=False, indent=2), encoding="utf-8")
    return all(x["status"] == "coletado_para_revisao" for x in report.values())

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if collect(args.out) else 1)
