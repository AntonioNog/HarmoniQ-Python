# HarmoniQ · Python

[![Pruebas](https://github.com/AntonioNog/HarmoniQ-Python/actions/workflows/test.yml/badge.svg)](https://github.com/AntonioNog/HarmoniQ-Python/actions/workflows/test.yml)

[Python](https://github.com/AntonioNog/HarmoniQ-Python) · [C++](https://github.com/AntonioNog/HarmoniQ-CPP) · [JavaScript](https://github.com/AntonioNog/HarmoniQ-JavaScript) · [Swift](https://github.com/AntonioNog/HarmoniQ-Swift)

Construye circuitos, simula ruido y exporta OpenQASM. Para la aritmética de grupos de clases, el motor de permutaciones conserva un bit por hilo y por entrada.

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
python3 -m examples.audit
```

## Grupos de clases con SPECULUM

```python
import harmoniq as hq

circuit = hq.class_group_multiply(width=2, variant="r_plus")
qasm = hq.export_reversible(circuit, version=3)
restored = hq.import_reversible(qasm)
print(restored.qubit_count)  # 770
print(hq.resources(1024))    # Resources(wires=177406, ccx=989208026)
```

Para una entrada concreta, la siguiente reducción lleva (3, 5, 4) a (2, 1, 3). El destino comienza a cero y cada palabra tiene ocho bits, con el bit menos significativo primero.

```python
import harmoniq as hq

c = hq.gauss_reduction(width=3)
src = [x >> i & 1 for x in (3, 5, 4) for i in range(8)]
bits = src + [0] * (c.qubit_count - 24)
out = hq.ReversiblePermutationEngine().run(c, bits)
assert out[:24] == src and not any(out[48:])
assert [sum(out[j+i] << i for i in range(8)) for j in (24, 32, 40)] == [2, 1, 3]
```

| Operación | Entrada | Destino XOR |
|---|---|---|
| `gauss_reduction(w)` | Tres palabras de w+5 bits | Tres de w+5 |
| `class_group_multiply(w, "r_plus")` o `"v1"` | Dos formas de anchos (w,w+1,w) | Tres de 2w+5 |

El término medio usa complemento a dos. El producto presupone formas primitivas reducidas del mismo discriminante negativo. Consulta el [contrato y las pruebas](https://github.com/AntonioNog/SPECULUM/tree/85783704d301adfdc649094c8d5900a80aa7e1cd). Los archivos en `harmoniq/_speculum/` proceden de ese commit, con la importación de `comun` adaptada al paquete.

**Escala.** Los constructores materializan anchos de 2 a 5. Para 1024 y 2048 usa `resources(w, variant)` con `reduction`, `v1` o `r_plus`. Para recorrer puertas sin guardar el circuito usa `gate_stream`. El motor reversible admite X, CX y CCX en estados de base, sin fases, medidas ni ruido. Por puerta el coste es constante para una entrada y crece con las palabras de máquina del plano para múltiples entradas. No envíes estos circuitos al simulador de amplitudes.

**Intercambio.** El lector estricto reconoce las salidas de `export_reversible` en OpenQASM 2 y 3 con un registro q y una operación por línea. Para las pruebas exhaustivas, `examples/audit.py` compara todos los hilos con la referencia. Los totales de cinco bits son 69 841 productos por variante y 55 087 reducciones.

## Uso con el cliente remoto

```bash
pip install -e .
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
de varios cúbits `cx cz swap rxx rzz ccx cphase`, y `controlled(...)`. Más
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
d = q.diagnose(service=hq.CURIOSITY)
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

## OpenQASM

```python
print(hq.to_openqasm(hq.QuantumCircuit.bell()))
```

## Pruebas

```bash
python -m pytest
```

92 pruebas cubren circuitos, aritmética de resultados, OpenQASM, la física del
simulador y de los canales de ruido contrastada contra fórmulas analíticas, el
contrato de serialización con el servidor, el viaje redondo y el mapeo de errores.

## Autoría

© 2026 José Antonio Noguerón Méndez. Todos los derechos reservados.

HarmoniQ es una librería independiente. PlanQ es el backend de referencia que
implementa, no su propietario.


## Desarrollo y soporte

Los ejemplos remotos requieren acceso al proveedor. Guarda las credenciales fuera del repositorio. Al informar un problema, incluye la versión de tu entorno, un circuito mínimo y el resultado esperado. Omite claves, tokens y datos de cuenta.
