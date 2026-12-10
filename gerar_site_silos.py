"""
Atualiza o site "Pendências dos Silos" a partir da planilha SITE_SILOS_PEDÊNCIAS.xlsx.

Uso (no PC, sempre que a planilha mudar):
    1. Deixe nesta pasta: este script, a planilha (.xlsx) e a pasta do site (com index.html)
    2. Rode:  py gerar_site_silos.py
    3. Suba no GitHub o "dados.json" e a pasta "img" (substituindo os antigos).

Lê as colunas: A = grupo, B = silo, C = vista, D = imagem colada na célula
(funciona com imagens "dentro da célula" e com imagens soltas por cima da planilha).

Precisa de:  pip install openpyxl
"""
import os
import re
import sys
import glob
import json
import hashlib
import zipfile
import posixpath
from datetime import datetime
from xml.etree import ElementTree as ET

import openpyxl

PASTA = os.path.dirname(os.path.abspath(__file__))
SITE = PASTA  # o site fica nesta mesma pasta
NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rd": "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata",
    "rv": "http://schemas.microsoft.com/office/spreadsheetml/2022/richvaluerel",
    "xlrd": "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def achar_planilha():
    if len(sys.argv) > 1:
        return sys.argv[1]
    arqs = [a for a in glob.glob(os.path.join(PASTA, "*.xlsx")) if not os.path.basename(a).startswith("~$")]
    if not arqs:
        sys.exit("Não achei a planilha .xlsx nesta pasta.")
    return max(arqs, key=os.path.getmtime)


def rels(z, caminho):
    """Lê um arquivo .rels e devolve {Id: caminho_completo}."""
    pasta = posixpath.dirname(posixpath.dirname(caminho))
    out = {}
    if caminho not in z.namelist():
        return out
    for r in ET.fromstring(z.read(caminho)).findall("pr:Relationship", NS):
        out[r.get("Id")] = posixpath.normpath(posixpath.join(pasta, r.get("Target")))
    return out


def imagens_na_celula(z, sheet_xml):
    """{'D1': 'xl/media/image1.png', ...} para imagens 'colocadas na célula' (Excel 365)."""
    if "xl/metadata.xml" not in z.namelist():
        return {}
    # vm (1..n) -> índice do rich value
    meta = ET.fromstring(z.read("xl/metadata.xml"))
    fut = [int(e.get("i")) for e in meta.iter("{%s}rvb" % NS["xlrd"])]
    vm_para_rv = []
    vmeta = meta.find("m:valueMetadata", NS)
    if vmeta is not None:
        for bk in vmeta.findall("m:bk", NS):
            rc = bk.find("m:rc", NS)
            vm_para_rv.append(fut[int(rc.get("v"))])
    else:
        vm_para_rv = fut
    # rich value -> índice do relacionamento
    rv = ET.fromstring(z.read("xl/richData/rdrichvalue.xml"))
    rv_para_rel = [int(e.findall("rd:v", NS)[0].text) for e in rv.findall("rd:rv", NS)]
    lista = ET.fromstring(z.read("xl/richData/richValueRel.xml")).findall("rv:rel", NS)
    ids = [e.get(R_ID) for e in lista]
    alvo = rels(z, "xl/richData/_rels/richValueRel.xml.rels")
    out = {}
    for c in ET.fromstring(sheet_xml).iter("{%s}c" % NS["m"]):
        vm = c.get("vm")
        if vm:
            try:
                out[c.get("r")] = alvo[ids[rv_para_rel[vm_para_rv[int(vm) - 1]]]]
            except (IndexError, KeyError):
                pass
    return out


def main():
    plan = achar_planilha()
    print(f"Lendo {os.path.basename(plan)} ...")
    z = zipfile.ZipFile(plan)
    wb = openpyxl.load_workbook(plan)
    ws = wb.worksheets[0]
    sheet_xml = z.read("xl/worksheets/sheet1.xml")
    na_celula = imagens_na_celula(z, sheet_xml)

    # imagens soltas por cima da planilha (ancoradas numa célula)
    soltas = {}
    for img in getattr(ws, "_images", []):
        try:
            a = img.anchor._from
            soltas[f"{openpyxl.utils.get_column_letter(a.col + 1)}{a.row + 1}"] = img._data()
        except Exception:
            pass

    os.makedirs(os.path.join(SITE, "img"), exist_ok=True)
    usadas = set()

    def salvar(dados):
        nome = hashlib.sha1(dados).hexdigest()[:12] + ".png"
        caminho = os.path.join(SITE, "img", nome)
        if not os.path.exists(caminho):
            with open(caminho, "wb") as f:
                f.write(dados)
        usadas.add(nome)
        return "img/" + nome

    linhas = []
    for row in ws.iter_rows(min_row=1):
        a, b, c = (row[i].value if len(row) > i else None for i in range(3))
        if not b:
            continue
        if str(b).strip().upper() in ("SILO", "TAG", "EQUIPAMENTO"):  # cabeçalho, se houver
            continue
        ref = f"D{row[0].row}"
        img = None
        if ref in na_celula:
            img = salvar(z.read(na_celula[ref]))
        elif ref in soltas:
            img = salvar(soltas[ref])
        linhas.append({"grupo": "" if a is None else str(a).strip(),
                       "silo": str(b).strip(), "vista": str(c or "").strip(), "img": img})

    # apaga imagens que não são mais usadas
    for f in os.listdir(os.path.join(SITE, "img")):
        if f not in usadas:
            os.remove(os.path.join(SITE, "img", f))

    pacote = {"atualizado": datetime.fromtimestamp(os.path.getmtime(plan)).strftime("%d/%m/%Y %H:%M"),
              "linhas": linhas}
    with open(os.path.join(SITE, "dados.json"), "w", encoding="utf-8") as f:
        json.dump(pacote, f, ensure_ascii=False, indent=0)
    silos = len({l["silo"] for l in linhas})
    print(f"Pronto! {len(linhas)} linhas, {silos} silos, {len(usadas)} imagens.")
    print("Agora suba no GitHub o dados.json e a pasta img.")


if __name__ == "__main__":
    main()
