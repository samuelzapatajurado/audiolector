# -*- coding: utf-8 -*-
"""Pruebas de las notas entre el PC y el iPhone.

Revisa la regla para juntar notas (servidor.unir_notas), que juntar no escriba
si nada cambia, que el servidor no pierda notas que llegaron mientras el visor
estaba abierto, y el intercambio por la carpeta de OneDrive
(ventana.intercambiar_notas) con lecturas de mentira en una carpeta temporal.
No toca las lecturas de verdad ni la carpeta del celular.

    C:\\Herramientas\\audiolector\\.venv\\Scripts\\python.exe pruebas\\prueba_notas_celular.py
"""
import json
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import audiolector as A  # noqa: E402
import servidor as SV  # noqa: E402


def nota(i, editada=1, **extra):
    n = {"id": i, "k0": 1, "o0": 0, "k1": 1, "o1": 4, "cita": "Hola", "color": "amarillo",
         "estilo": "resaltado", "nota": "", "creada": 1, "editada": editada}
    n.update(extra)
    return n


def prueba_unir():
    a = [nota("x", 5, color="verde"), nota("y", 1)]
    b = [nota("x", 3, color="azul"), nota("z", 2, k0=0), nota("y", 9, borrada=True)]
    juntas = {n["id"]: n for n in SV.unir_notas(a, b)}
    assert set(juntas) == {"x", "y", "z"}
    assert juntas["x"]["color"] == "verde", "gana la editada despues"
    assert juntas["y"].get("borrada"), "un borrado mas nuevo tambien gana"
    assert SV.unir_notas(a, b)[0]["id"] == "z", "en orden de texto"
    empate = SV.unir_notas([nota("q", 4, color="rojo")], [nota("q", 4, color="azul")])
    assert empate[0]["color"] == "rojo", "si empatan, la primera"
    assert "perdida" not in SV.unir_notas([nota("p", 1, perdida=True)], [])[0]
    assert SV.unir_notas([{"sin": "id"}, "basura"], None) == []


def lectura_de_mentira(salidas, nombre, titulo, notas=None):
    c = salidas / nombre
    c.mkdir()
    (c / "visor.html").write_text("<html></html>", encoding="utf-8")
    (c / "lectura.json").write_text(json.dumps({"titulo": titulo, "tramo": "completo"}), encoding="utf-8")
    if notas is not None:
        SV.guardar_notas(c, notas)
    return c


def prueba_juntar_sin_escribir_de_mas():
    with tempfile.TemporaryDirectory() as t:
        c = lectura_de_mentira(Path(t), "L1", "Uno", [nota("a", 1)])
        hora = (c / "notas.json").stat().st_mtime_ns
        time.sleep(0.02)
        assert SV.juntar_notas(c, [nota("a", 1)]) == 0
        assert (c / "notas.json").stat().st_mtime_ns == hora, "nada cambio: no se escribe"
        assert SV.juntar_notas(c, [nota("b", 2), nota("a", 3, nota="hola")]) == 1
        notas, d = SV.leer_notas(c)
        assert {n["id"] for n in notas} == {"a", "b"} and d.get("rehacer_md")
        assert [n for n in notas if n["id"] == "a"][0]["nota"] == "hola"


def prueba_servidor_no_pierde():
    """El visor abierto guarda su lista (sin las del iPhone): el servidor las conserva y avisa."""
    with tempfile.TemporaryDirectory() as t:
        salidas = Path(t)
        c = lectura_de_mentira(salidas, "L1", "Uno", [nota("a", 1), nota("del_iphone", 2)])
        s = SV.Servidor(salidas, "c" * 20, 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{s.server_port}/{'c' * 20}/l/L1/notas.json"
            cuerpo = json.dumps({"notas": [nota("a", 5, color="azul")], "md": "# Notas"}).encode("utf-8")
            pedido = urllib.request.Request(url, data=cuerpo, method="PUT",
                                            headers={"Content-Type": "application/json"})
            abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with abridor.open(pedido, timeout=5) as r:
                respuesta = json.loads(r.read())
            assert respuesta["faltan"] is True
            notas, d = SV.leer_notas(c)
            assert {n["id"] for n in notas} == {"a", "del_iphone"}
            assert [n for n in notas if n["id"] == "a"][0]["color"] == "azul"
            assert d.get("rehacer_md")
            # Con todas, ya no faltan.
            cuerpo = json.dumps({"notas": notas, "md": "# Notas"}).encode("utf-8")
            pedido = urllib.request.Request(url, data=cuerpo, method="PUT",
                                            headers={"Content-Type": "application/json"})
            with abridor.open(pedido, timeout=5) as r:
                assert json.loads(r.read())["faltan"] is False
            assert not SV.leer_notas(c)[1].get("rehacer_md")
        finally:
            s.shutdown()
            s.server_close()


def prueba_intercambio_por_onedrive():
    from ui_web import nucleo as V
    with tempfile.TemporaryDirectory() as t:
        salidas, cel = Path(t) / "salidas", Path(t) / "OneDrive"
        salidas.mkdir()
        cel.mkdir()
        c1 = lectura_de_mentira(salidas, "Lectura_uno", "Lectura uno", [nota("pc1", 1)])
        c2 = lectura_de_mentira(salidas, "Lectura_dos", "Lectura dos", [nota("pc2", 1)])
        lectura_de_mentira(salidas, "Lectura_tres", "Lectura tres")
        # Solo la uno tiene su paquete en OneDrive.
        (cel / "Lectura uno (Audiolector).zip").write_bytes(b"PK")
        # El iPhone mando notas de la uno (con otro nombre de archivo, como "Guardar en Archivos" a veces lo deja),
        # y un archivo de una lectura que no esta en este PC.
        (cel / "Otra cosa (notas del iPhone) 2.json").write_text(json.dumps({
            "formato": A.NOTAS_FORMATO, "id": A.id_de_lectura(c1), "desde": "iphone",
            "notas": [nota("tel1", 4), nota("pc1", 7, borrada=True)]}), encoding="utf-8")
        # Tambien un archivo exportado desde Android / otro celular ("notas del celular").
        (cel / "Lectura uno (notas del celular).json").write_text(json.dumps({
            "formato": A.NOTAS_FORMATO, "id": A.id_de_lectura(c1), "desde": "celular",
            "notas": [nota("and1", 6)]}), encoding="utf-8")
        (cel / "Ajena (notas del iPhone).json").write_text(json.dumps({
            "formato": A.NOTAS_FORMATO, "id": "0000000000000000", "notas": [nota("z", 1)]}), encoding="utf-8")
        (cel / "Rota (notas del iPhone).json").write_text("{no es json", encoding="utf-8")
        antes = A.SALIDAS
        A.SALIDAS = salidas
        try:
            juntadas, escritas = V.intercambiar_notas(cel)
            assert (juntadas, escritas) == (2, 1), (juntadas, escritas)
            notas = {n["id"]: n for n in SV.leer_notas(c1)[0]}
            assert set(notas) == {"pc1", "tel1", "and1"} and notas["pc1"].get("borrada")
            assert [n["id"] for n in SV.leer_notas(c2)[0]] == ["pc2"], "la otra lectura no se toca"
            del_pc = json.loads((cel / ("Lectura uno" + A.NOTAS_DEL_PC)).read_text(encoding="utf-8"))
            assert del_pc["formato"] == A.NOTAS_FORMATO and del_pc["id"] == A.id_de_lectura(c1)
            assert {n["id"] for n in del_pc["notas"]} == {"pc1", "tel1", "and1"}
            assert not (cel / ("Lectura dos" + A.NOTAS_DEL_PC)).exists(), "sin paquete alla, no se escribe"
            # Otra vez: nada nuevo, nada que escribir.
            assert V.intercambiar_notas(cel) == (0, 0)
        finally:
            A.SALIDAS = antes


PRUEBAS = [prueba_unir, prueba_juntar_sin_escribir_de_mas, prueba_servidor_no_pierde, prueba_intercambio_por_onedrive]

if __name__ == "__main__":
    malas = 0
    for p in PRUEBAS:
        try:
            p()
            print("bien ", p.__name__)
        except Exception as e:
            malas += 1
            print("MAL  ", p.__name__, type(e).__name__, e)
    print(f"{len(PRUEBAS) - malas}/{len(PRUEBAS)}")
    sys.exit(1 if malas else 0)
