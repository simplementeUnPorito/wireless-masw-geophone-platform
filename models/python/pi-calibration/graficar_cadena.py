"""Graficas del modelo de cadena. Tres figuras y una traza temporal.

La traza es lo pedido: poder ver DESPUES como fue evolucionando la
calibracion, no solo el veredicto final.
"""
import json, statistics as st
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import modelo_cadena as m

SAL = Path("resultados_cadena"); SAL.mkdir(exist_ok=True)
FONDO, TINTA = "#faf9f7", "#1a1a1a"

def corrida(estr, mult, ki=(1,32), n=50, vueltas=1):
    errs, ts, ok = [], [], 0
    for r in range(n):
        p = m.planta_nueva(1,1,m.OFFSET_TIPICO_MV, semilla=5000+r, desajuste=m.DESAJUSTE)
        s = m.Sintonia(ki_num=ki[0], ki_div=ki[1], mult_tau=(mult if estr=='por_etapa' else 0.0))
        R = m.calibrar(p,s,con_traza=False) if estr=='por_etapa' else m.calibrar_grueso_fino(p,s,mult,vueltas)
        ts.append(R.tiempo_s)
        if all(R.ok_por_etapa.values()):
            ok += 1; errs.append(max(abs(v) for v in R.error_asentado_mv.values()))
    return (st.median(errs) if errs else float("nan")), st.median(ts), 100.0*ok/n

mults = [0,1,2,3,4,5,6]
pe = [corrida('por_etapa', x) for x in mults]
gf = [corrida('grueso_fino', x) for x in mults]
# Iterado: la version que corrige la tendencia invertida del anterior.
gi = [corrida('grueso_fino', 1, vueltas=v) for v in (1,2,3,4,5,6,7)]

# --- Fig 1: error y tiempo contra multiplicador de tau ---------------------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=FONDO)
for ax in (a1, a2): ax.set_facecolor(FONDO)
a1.plot(mults, [p[0] for p in pe], "o-", color="#c1440e", label="esperar en cada etapa")
a1.plot(mults, [g[0] for g in gf], "s-", color="#1f6f8b", label="gruesa + 1 espera + fina")
a1.plot(mults, [g[0] for g in gi], "^-", color="#3f7d20", label="gruesa + N x (espera 1 tau + fina)")
a1.axhline(20, ls="--", lw=1, color="#888")
a1.text(6, 21, "objetivo 20 mV", ha="right", fontsize=8, color="#666")
a1.set_xlabel("multiplicador de tau  /  vueltas N"); a1.set_ylabel("error asentado, mediana [mV]")
a1.set_yscale("log"); a1.legend(fontsize=8); a1.set_title("Error", color=TINTA)
a2.plot(mults, [p[1] for p in pe], "o-", color="#c1440e")
a2.plot(mults, [g[1] for g in gf], "s-", color="#1f6f8b")
a2.plot(mults, [g[1] for g in gi], "^-", color="#3f7d20")
a2.axhline(300, ls="--", lw=1, color="#888")
a2.text(6, 312, "presupuesto 5 min", ha="right", fontsize=8, color="#666")
a2.set_xlabel("multiplicador de tau  /  vueltas N"); a2.set_ylabel("tiempo total [s]")
a2.set_title("Costo", color=TINTA)
fig.suptitle(f"tau = {m.TAU_MEDIDO_S} s medido  (R4·C1 = {m.TAU_ESQUEMATICO_S:.1f} s del esquematico)",
             fontsize=9, color="#666")
fig.tight_layout(); fig.savefig(SAL/"01_multiplicador_tau.png", dpi=140, facecolor=FONDO)

# --- Fig 2: traza temporal de una calibracion ------------------------------
p = m.planta_nueva(1,1,m.OFFSET_TIPICO_MV, semilla=5007, desajuste=m.DESAJUSTE)
R = m.calibrar(p, m.Sintonia(mult_tau=2.0), con_traza=True)
fig, ax = plt.subplots(figsize=(10, 4.2), facecolor=FONDO); ax.set_facecolor(FONDO)
col = {0:"#c1440e",1:"#1f6f8b",2:"#3f7d20",3:"#7d3c98"}
for et in range(4):
    pts = [(t, v/m.CUENTAS_POR_MV) for (t,e,_,v,_) in R.traza if e == et]
    if pts: ax.plot([x for x,_ in pts], [y for _,y in pts], ".-", ms=3, lw=1,
                    color=col[et], label=m.NOMBRES[et])
ax.axhspan(-20, 20, color="#3f7d20", alpha=0.08)
ax.set_xlabel("tiempo [s]"); ax.set_ylabel("tap medido [mV]")
ax.set_title("Traza de una calibracion, 2 tau por etapa", color=TINTA)
ax.legend(fontsize=8, ncol=4)
fig.tight_layout(); fig.savefig(SAL/"02_traza_calibracion.png", dpi=140, facecolor=FONDO)

# --- Fig 3: Ki -------------------------------------------------------------
ki = json.load(open(SAL/"ki.json"))
fig, ax = plt.subplots(figsize=(7.5, 4), facecolor=FONDO); ax.set_facecolor(FONDO)
et = list(ki); err = [ki[k]["error_mv"] for k in et]; inv = [ki[k]["inversiones"] for k in et]
ax.bar(range(len(et)), err, color="#1f6f8b", alpha=.85)
ax.set_xticks(range(len(et))); ax.set_xticklabels(et); ax.set_ylabel("error asentado [mV]")
ax.set_xlabel("Ki"); ax.set_ylim(0, max(err)*1.35)
ax2 = ax.twinx(); ax2.plot(range(len(et)), inv, "o--", color="#c1440e", label="inversiones del DAC")
ax2.set_ylabel("inversiones de sentido", color="#c1440e"); ax2.legend(fontsize=8)
ax.set_title("El Ki no mueve el error, pero agrega oscilacion", color=TINTA)
fig.tight_layout(); fig.savefig(SAL/"03_ki.png", dpi=140, facecolor=FONDO)

json.dump({"mult_tau": mults,
           "por_etapa": [{"error_mv":p[0],"tiempo_s":p[1],"exito_pct":p[2]} for p in pe],
           "grueso_fino": [{"error_mv":g[0],"tiempo_s":g[1],"exito_pct":g[2]} for g in gf],
           "grueso_fino_iterado": [{"vueltas":v,"error_mv":g[0],"tiempo_s":g[1],"exito_pct":g[2]}
                                   for v,g in zip((1,2,3,4,5,6,7), gi)]},
          open(SAL/"comparacion_estrategias.json","w"), indent=1)
print("figuras:", *[f.name for f in sorted(SAL.glob('*.png'))])
