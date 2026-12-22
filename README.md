<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/encabezado-oscuro.svg">
    <img src="assets/encabezado-claro.svg" alt="HarmoniQ | Python" width="820">
  </picture>
</p>

[![Pruebas](https://github.com/AntonioNog/HarmoniQ-Python/actions/workflows/test.yml/badge.svg)](https://github.com/AntonioNog/HarmoniQ-Python/actions/workflows/test.yml)
![Requisito](https://img.shields.io/badge/Python-3.10%2B-7293CB?style=flat&labelColor=3d4450)

# HarmoniQ para Python

Librería de programación cuántica: construye circuitos, los valida, los dibuja,
los simula en tu máquina, los guarda en HQC, los ejecuta en un backend y
analiza los resultados.

**Trae un simulador local**, así que puedes ejecutar un circuito y ver su vector
de estado sin red, sin credenciales y sin costo.

HarmoniQ es **independiente del proveedor**. El lenguaje de circuitos no depende
de ningún servidor. Para ejecutar en remoto se elige un `Backend`; el que viene
listo es PlanQ.

## Instalación

```bash
pip install git+https://github.com/AntonioNog/HarmoniQ-Python.git@1.1.0
```

Requiere Python 3.10 o superior. La única dependencia es numpy.

## Empezar: tres líneas

```python
import harmoniq as hq

q = hq.connect(api_key="qk_live_…")
run = q.run(hq.QuantumCircuit.bell(), shots=1024)
print(run.counts)
```

```
11 │████████████████████████████████  50.1% (513)
00 │███████████████████████████████   49.9% (511)
```

`connect` valida la credencial contra el backend antes de devolverte el cliente.
La validación **no consume créditos**.

## El código del compositor

Lo que la plataforma escribe en el panel de código corre tal cual con esta
librería:

```python
import harmoniq
from math import pi

harmoniq.configure(api_key="qk_live_…")

circuit = harmoniq.Circuit(qubits=2, bits=2)
circuit.h(0)
circuit.crx(0, 1, pi / 2)
circuit.measure(0, 0)
circuit.measure(1, 1)

result = harmoniq.execute.circuit(circuit, shots=1024, computer="Hopper")
print(result.counts)
```

La API key también se toma de la variable de entorno `HARMONIQ_API_KEY` si no
llamas a `configure`. Las computadoras son Hopper, Hermann y Harriet.

## Circuitos

```python
c = (hq.QuantumCircuit(3)
     .h(0)
     .cx(0, 1)
     .ccx(0, 1, 2)
     .measure_all())

print(c.diagram())
```

```
q0 ├──H────●────●──┤
q1 ├───────X────●──┤
q2 ├────────────X──┤
meas: 0,1,2
```

Compuertas: `x y z h s t sdg tdg sx sxdg i`, rotaciones `rx ry rz phase u`,
de dos cúbits `cx cy cz ch csx cp crx cry crz swap rxx ryy rzz rzx iswap ecr`,
de tres o más `ccx ccz cswap rccx rc3x`, y `controlled(...)`. Más
`barrier`, `reset`, `measure(q, into=b)` y `measure_all()`.

Listos: `QuantumCircuit.bell()`, `.ghz(n)`, `.uniform(n)`, `.qft(n)`, `.rotation(θ)`.

## Simulador local

```python
sim = hq.local(seed=42)

run = sim.run(hq.QuantumCircuit.bell(), shots=1024)

estado = sim.statevector(hq.QuantumCircuit.bell())
estado.probability("11")        # 0.5
estado.bloch(0)                 # (0, 0, 0) ← señal de entrelazamiento
estado.norm                     # 1.0
```

Hasta 22 cúbits sin ruido y 10 con ruido.

### Ruido

Sin ruido evoluciona un **vector de estado**; con ruido, una **matriz de
densidad** exacta. El camino se elige solo.

```python
options = hq.RunOptions(
    shots=2048,
    noise=hq.NoiseModel(
        depolarizing_single=0.001,
        depolarizing_two=0.01,
        dephasing=0.002,
        amplitude_damping=0.001,
        readout_error=0.01))

run = sim.run(circuito, options=options)

rho = sim.density_matrix(circuito, options.noise)
rho.purity          # 1 si es puro, menos con ruido
rho.trace           # siempre 1
```

Los parámetros físicos de iones atrapados también actúan en local: si fijas
`temperature`, `magnetic_field_stability` o `laser_intensity_noise` sin dar un
`NoiseModel`, se deriva con `NoiseModel.trapped_ion(...)`. Esa traducción es la
convención de HarmoniQ, calibrable con `TrappedIonCalibration`, y **no reproduce
número por número el modelo de ningún backend remoto**.

## Resultados

```python
run.counts.probabilities
run.counts.most_likely
run.counts.ranked
run.counts.marginal([0])
run.counts.expectation_z(0)
run.counts.parity
run.counts.entropy
run.counts.histogram()
```

El índice 0 es el carácter de más a la izquierda.

## Registro

Por omisión imprime en consola con nivel `INFO`.

```python
q = hq.connect(api_key=clave, log_level=hq.LogLevel.DEBUG)
```

```
HarmoniQ 19:33:12 ✓ red         POST /api-keys/backends → 200
    duración     412 ms
    respuesta    1.2 KB
HarmoniQ 19:33:12 ✗ ejecución   no se pudo ejecutar el circuito
    causa       Saldo insuficiente para ejecutar la simulación
    sugerencia  recarga créditos o reduce los disparos y los cúbits
```

Niveles de `SILENT` a `TRACE`. **Las credenciales nunca se imprimen.**

## Diagnóstico contra tu backend

```python
d = q.diagnose(service=hq.HOPPER)
print(d.report)
```

Revisa credencial, ruta, estimación de costo, ejecución real y la **convención
de orden de bits**, comparando el servidor con el simulador local. Un desacuerdo
ahí invierte en silencio todos los resultados asimétricos.

## Viaje redondo con el compositor

```python
guardado = q.circuits_save(circuito, name="GHZ de 3")
recuperado = q.circuits_load(guardado["id"])
```

Conserva la posición de cada compuerta en la rejilla. Las mediciones viajan como
compuertas `measure`; ese formato no lleva el bit clásico de destino, así que un
mapeo distinto del identidad no sobrevive.

## HQC, el formato nativo

HQC es el formato propio de HarmoniQ para guardar, compartir y editar
circuitos. Dos superficies del mismo modelo, las dos **sin pérdida**: texto
(`.hqc`) para leer y editar a mano, JSON (`.hqcj`) para la web y las APIs. La
especificación está en [HQC.md](HQC.md).

```python
text = hq.to_hqc(hq.QuantumCircuit.bell(), run=hq.RunOptions(shots=1024))
open("bell.hqc", "w").write(text)
```

```
harmoniq 1
circuit "Bell" qubits 2 clbits 2

h       q0 @0,0
cx      q0 -> q1 @1,0
measure q0 q1 -> c0 c1

run shots=1024 basis=Z method=auto priority=normal
```

Y de vuelta:

```python
documento = hq.from_hqc(open("bell.hqc").read())
documento.circuit   # el circuito, con su rejilla intacta
documento.run       # RunOptions(shots=1024, …)
```

El JSON lleva el mismo contenido, para la plataforma y el compositor:

```python
hq.to_hqc_json(hq.QuantumCircuit.bell())   # y hq.from_hqc_json(texto)
```

### Qué carga HQC que OpenQASM 2.0 no puede

| | OpenQASM 2.0 | HQC 1 |
|---|---|---|
| Rejilla del compositor (columna, fila) | no | sí |
| Parámetros de ruido | no | sí |
| Configuración de ejecución (disparos, base, servicio, semilla) | no | sí |
| Metadatos | no | sí |
| Vocabulario completo (`ecr`, `iswap`, `rzx`, `cmult`, `phase_disk`, `q`) sin descomponer | no | sí |
| Lectura, no solo escritura | no la implementamos | sí |
| Ángulos que vuelven idénticos al doble original | no garantizado | sí |

Lo que HQC **no** mejora es la interoperabilidad: OpenQASM lo lee todo el
mundo y eso es efecto de red, no una propiedad del diseño. Por eso el puente a
OpenQASM se queda.

### Garantías, verificadas

- **Round-trip exacto.** Compuertas, controles, ángulos, mediciones y rejilla
  vuelven idénticos. Los ángulos, bit a bit: comprobado con 50 010 valores,
  subnormales y extremos incluidos.
- **El mismo archivo en los cinco lenguajes**, byte por byte, en las dos
  superficies. Por eso la serialización JSON está definida en la
  especificación y no delegada a la librería del lenguaje: si se delegara,
  Python escribiría `1.0` donde JavaScript escribe `1`.
- **Cada puerto lee el archivo de los otros cuatro** y lo reescribe idéntico.
- **Errores con línea y columna.** Un archivo mal formado nunca produce un
  circuito a medias: o sale completo, o sale un error.

## OpenQASM, como puente

```python
print(hq.to_openqasm(hq.QuantumCircuit.bell()))
```

## Pruebas

```bash
python -m pytest
```

205 pruebas cubren circuitos, aritmética de resultados, HQC, OpenQASM, la física del
simulador y de los canales de ruido contrastada contra fórmulas analíticas, el
contrato de serialización con el servidor, el viaje redondo y el mapeo de errores.

## Novedades de la 1.1.0

- **Quince compuertas con método propio**: `cy ch csx crx cry crz ccz cswap ryy
  rzx iswap ecr rccx rc3x`, y `cp` como nombre corto de `cphase`. El simulador
  las aplica exactas, con y sin ruido.
- **Guardar en la plataforma ya funciona**: la API exige un identificador por
  compuerta y la 1.0.0 no lo enviaba.
- **Se leen los circuitos del compositor con compuertas nuevas**, que la 1.0.0
  rechazaba (`cz`, `cswap`, `iswap`…).
- **`execute.circuit` y `configure`**: el código que escribe el compositor.
- **OpenQASM** descompone lo que `qelib1.inc` no trae en vez de fallar.

Nada de lo anterior cambia: un programa escrito para la 1.0.0 corre igual. Al
revés, un archivo HQC con `ryy`, `rzx`, `iswap` o `ecr` necesita la 1.1.0.

## Límites, sin adornos

- HQC no mejora la interoperabilidad y no pretende hacerlo: OpenQASM lo lee
  todo el ecosistema y eso es efecto de red. El puente a OpenQASM sigue ahí, y
  sigue siendo solo de salida: no hay lector de OpenQASM en ninguno de los
  cinco puertos.
- Los ángulos parametrizados por nombre (`ry q0 angle=theta`) están reservados
  para HQC 2. La versión 1 los rechaza; no están implementados y no se simula
  que lo estén.
- El simulador local es un vector de estado denso. No hay ventaja cuántica
  aquí, es álgebra lineal, y su aleatoriedad es pseudoaleatoria, reproducible
  con semilla, no apta para criptografía.
- El modelo de ruido de iones atrapados es una convención de HarmoniQ,
  calibrable, que no reproduce número por número el de ningún backend remoto.

## Autoría

© 2026 José Antonio Noguerón Méndez. Todos los derechos reservados.

HarmoniQ es una librería independiente. PlanQ es el backend de referencia que
implementa, no su propietario.
