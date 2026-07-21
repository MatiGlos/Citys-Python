from flask import Flask, render_template, request, jsonify
import sqlite3
import os
import re
from datetime import datetime
import unicodedata
import csv

app = Flask(__name__)
DB_PATH = 'ciudades.db'

# --------------------------
# Funciones auxiliares
# --------------------------

def eliminar_tildes_y_signos(texto):
    texto = unicodedata.normalize('NFD', texto)
    return ''.join(c for c in texto if unicodedata.category(c) != 'Mn' and (c.isalnum() or c.isspace())).strip().upper()

def normalizar_datos():
    if not os.path.exists("datos.txt"):
        return
    with open("datos.txt", "r", encoding="utf-8") as f:
        lineas = f.readlines()
    ciudades = set()
    for linea in lineas:
        nombre = linea.strip().split(". ", 1)[-1].strip()
        nombre = eliminar_tildes_y_signos(nombre)
        ciudades.add(nombre)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS ciudades_norm")
    cur.execute("CREATE TABLE ciudades_norm (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre_ciudad TEXT UNIQUE NOT NULL)")
    for ciudad in sorted(ciudades):
        cur.execute("INSERT INTO ciudades_norm (nombre_ciudad) VALUES (?)", (ciudad,))
    conn.commit()
    conn.close()

def parsear_fecha(fecha_raw):
    if not fecha_raw or "a.C." in fecha_raw or "alrededor" in fecha_raw:
        return None
    fecha_raw = fecha_raw.strip()
    fecha_raw = fecha_raw.replace("–", "-").replace(".", "-").replace("/", "-")
    formatos = ["%d-%m-%Y", "%Y-%m-%d", "%d-%m-%y", "%Y/%m/%d", "%d/%m/%Y", "%d/%m/%y"]
    for fmt in formatos:
        try:
            return datetime.strptime(fecha_raw, fmt)
        except:
            continue
    return None

def calcular_edad(nacimiento):
    hoy = datetime.today()
    return hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))

# --------------------------
# Función nueva para direcciones
# --------------------------

def descomponer_direccion(direccion):
    partes = [p.strip() for p in direccion.split(',') if p.strip()]

    nombre_calle = ""
    numero_calle = ""
    ciudad_estado_provincia = ""
    pais = ""

    if len(partes) >= 4:
        nombre_calle = partes[0]
        numero_calle = partes[1]
        ciudad_estado_provincia = ', '.join(partes[2:-1])
        pais = partes[-1]
    elif len(partes) == 3:
        nombre_calle = partes[0]
        ciudad_estado_provincia = partes[1]
        pais = partes[2]
    elif len(partes) == 2:
        ciudad_estado_provincia = partes[0]
        pais = partes[1]
    elif len(partes) == 1:
        ciudad_estado_provincia = partes[0]

    return nombre_calle, numero_calle, ciudad_estado_provincia, pais

# --------------------------
# Rutas de Flask
# --------------------------

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/buscar")
def buscar():
    ciudad = request.args.get("ciudad", "").upper()
    ciudad = eliminar_tildes_y_signos(ciudad)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT nombre_ciudad FROM ciudades_norm WHERE nombre_ciudad LIKE ?", (f"%{ciudad}%",))
    resultados = [row[0] for row in cur.fetchall()]
    conn.close()
    return jsonify(resultados)

@app.route("/todas")
def todas():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT nombre_ciudad FROM ciudades_norm ORDER BY nombre_ciudad")
    resultados = [row[0] for row in cur.fetchall()]
    conn.close()
    return jsonify(resultados)

@app.route("/filtrar")
def filtrar_por_letra():
    letra = request.args.get("letra", "ALL").upper()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    if letra == "ALL":
        cur.execute("SELECT nombre_ciudad FROM ciudades_norm ORDER BY nombre_ciudad")
    else:
        cur.execute("SELECT nombre_ciudad FROM ciudades_norm WHERE nombre_ciudad LIKE ? ORDER BY nombre_ciudad", (f"{letra}%",))
    resultados = [row[0] for row in cur.fetchall()]
    conn.close()
    return jsonify(resultados)

@app.route("/fechas")
def fechas():
    return render_template("fechas.html")

@app.route("/lugares")
def lugares():
    return render_template("lugares.html")

@app.route("/procesar_fechas")
def procesar_fechas():
    try:
        if not os.path.exists("personas.txt"):
            return jsonify([])

        personajes = set()
        resultados = []
        salida = []

        with open("personas.txt", "r", encoding="utf-8") as f:
            for linea in f:
                if ". " not in linea:
                    continue

                partes = linea.strip().split(". ", 1)
                if len(partes) != 2:
                    continue

                nombre = partes[1].split(" - ")[0].strip()
                fecha_raw = partes[1].split(" - ")[-1].strip()

                nombre = eliminar_tildes_y_signos(nombre)

                if nombre in personajes:
                    continue
                personajes.add(nombre)

                fecha = parsear_fecha(fecha_raw)
                if not fecha:
                    continue

                edad = calcular_edad(fecha)
                hoy = datetime.today()
                cumple = fecha.day == hoy.day and fecha.month == hoy.month

                resultados.append({
                    "nombre": nombre.title(),
                    "fecha_nacimiento": fecha.strftime("%d-%m-%Y"),
                    "edad": edad,
                    "cumple": cumple
                })

                salida.append(f"{nombre.title()} - {fecha.strftime('%Y-%m-%d')}")

        with open("fnac_famosos_norm.txt", "w", encoding="utf-8") as fout:
            for linea in sorted(salida):
                fout.write(linea + "\n")

        return jsonify(sorted(resultados, key=lambda x: x['nombre']))

    except Exception as e:
        print("Error procesando fechas:", e)
        return jsonify({"error": "Hubo un problema procesando los datos"}), 500

@app.route('/lugares/procesar')
def procesar_lugares():
    with open('ubicaciones.txt', 'r', encoding='latin-1') as f:
        lineas = f.readlines()

    lugares_set = set()
    geo_set = set()
    direcciones_set = set()
    direcciones_final = []

    for idx, linea in enumerate(lineas):
        partes = linea.strip().split(";")
        if len(partes) != 3:
            continue
        lugar, direccion_completa, geo = partes

        lugar = lugar.strip()
        direccion_completa = direccion_completa.strip()
        geo = geo.strip()

        clave = (lugar.lower(), direccion_completa.lower(), geo)
        if clave in direcciones_set:
            continue
        direcciones_set.add(clave)

        lugares_set.add(lugar)
        geo_set.add(geo)

        nombre_calle, numero_calle, ciudad_estado, pais = descomponer_direccion(direccion_completa)

        direcciones_final.append(f"{idx+1};{nombre_calle};{numero_calle};{ciudad_estado};{pais}")

    return jsonify({
        "lugares": sorted(lugares_set),
        "georeferencias": sorted(geo_set),
        "direcciones": direcciones_final
    })

if __name__ == "__main__":
    normalizar_datos()
    app.run(debug=True)
