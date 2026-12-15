"""HQC: round-trip exacto, errores con posición y ángulos bit a bit."""
import math
import random

import pytest

import harmoniq as hq
from harmoniq.hqc import (HqcError, format_angle, from_hqc, from_hqc_json,
                          parse_angle, to_hqc, to_hqc_json)


def rich_circuit() -> hq.QuantumCircuit:
    c = hq.QuantumCircuit(3, name="Rico")
    c.h(0).cx(0, 1).ry(2, math.pi / 3).u(0, 0.2, 0.4, 0.6)
    c.ccx(0, 1, 2).swap(0, 1).rzz(0, 1, 0.75).barrier().measure_all()
    return c


def assert_same_circuit(back: hq.QuantumCircuit, original: hq.QuantumCircuit) -> None:
    assert back.qubit_count == original.qubit_count
    assert back.clbit_count == original.clbit_count
    assert back.name == original.name
    assert len(back.placed_gates) == len(original.placed_gates)
    for actual, expected in zip(back.placed_gates, original.placed_gates):
        assert actual.gate.kind == expected.gate.kind
        assert list(actual.gate.targets) == list(expected.gate.targets)
        assert list(actual.gate.controls) == list(expected.gate.controls)
        assert list(actual.gate.angles) == list(expected.gate.angles)
        assert actual.column == expected.column
        assert actual.row == expected.row
    assert len(back.measurements) == len(original.measurements)
    for actual, expected in zip(back.measurements, original.measurements):
        assert list(actual.qubits) == list(expected.qubits)
        assert list(actual.classical_bits) == list(expected.classical_bits)


# --- Ángulos ----------------------------------------------------------------


def test_notacion_de_pi_para_multiplos_exactos():
    assert format_angle(math.pi) == "pi"
    assert format_angle(-math.pi) == "-pi"
    assert format_angle(math.pi / 2) == "pi/2"
    assert format_angle(math.pi / 3) == "pi/3"
    assert format_angle(math.pi / 4) == "pi/4"
    assert format_angle(3 * math.pi / 4) == "3*pi/4"
    assert format_angle(0.0) == "0"


def test_los_angulos_de_pi_vuelven_exactos():
    for denominator in (1, 2, 3, 4, 6, 8, 12, 16):
        for numerator in range(-8, 9):
            if numerator == 0:
                continue
            value = (numerator * math.pi) / denominator
            assert parse_angle(format_angle(value)) == value


def test_cualquier_doble_vuelve_exacto():
    random.seed(20261214)
    values = [random.uniform(-10, 10) for _ in range(500)]
    values += [1e-300, 1e300, 0.1, 1 / 3, math.e, 2.2250738585072014e-308]
    for value in values:
        assert parse_angle(format_angle(value)) == value


def test_el_angulo_del_circuito_sobrevive_bit_a_bit():
    random.seed(7)
    for _ in range(200):
        angle = random.uniform(-math.tau, math.tau)
        c = hq.QuantumCircuit(1)
        c.ry(0, angle).measure_all()
        back = from_hqc(to_hqc(c)).circuit
        assert back.placed_gates[0].gate.angles[0] == angle


def test_rechaza_angulos_invalidos():
    with pytest.raises(HqcError):
        parse_angle("tau")
    with pytest.raises(HqcError):
        parse_angle("pi/0")
    with pytest.raises(HqcError):
        parse_angle("")


# --- Texto ------------------------------------------------------------------


def test_cabecera_y_circuito():
    text = to_hqc(hq.QuantumCircuit.bell())
    assert text.startswith("harmoniq 1\n")
    assert 'circuit "Bell" qubits 2 clbits 2' in text
    assert text.endswith("\n")


def test_round_trip_de_texto_es_exacto():
    original = rich_circuit()
    text = to_hqc(original)
    back = from_hqc(text).circuit
    assert_same_circuit(back, original)
    assert to_hqc(back) == text


def test_conserva_la_rejilla():
    original = hq.QuantumCircuit.ghz(4)
    back = from_hqc(to_hqc(original)).circuit
    assert [p.column for p in back.placed_gates] == [p.column for p in original.placed_gates]
    assert [p.row for p in back.placed_gates] == [p.row for p in original.placed_gates]
    assert back.depth == original.depth


def test_el_circuito_leido_se_ejecuta_igual():
    original = hq.QuantumCircuit.ghz(3)
    back = from_hqc(to_hqc(original)).circuit
    a = hq.local(seed=5).run(original, shots=1024)
    b = hq.local(seed=5).run(back, shots=1024)
    assert a.counts == b.counts


def test_el_circuito_leido_se_puede_extender():
    back = from_hqc(to_hqc(hq.QuantumCircuit.bell())).circuit
    previous = back.depth
    back.x(0)
    assert back.placed_gates[-1].column == previous
    assert back.depth == previous + 1


def test_run_y_noise_sobreviven():
    options = hq.RunOptions(shots=512, basis="X", service="Curiosity", seed=11)
    noise = hq.NoiseModel(depolarizing_two=0.01, dephasing=0.002)
    document = from_hqc(to_hqc(rich_circuit(), run=options, noise=noise))
    assert document.run.shots == 512
    assert document.run.basis == "X"
    assert document.run.service == "Curiosity"
    assert document.run.seed == 11
    assert document.noise.depolarizing_two == 0.01
    assert document.noise.dephasing == 0.002
    assert document.noise.depolarizing_single == 0


def test_meta_sobrevive():
    document = from_hqc(to_hqc(rich_circuit(), meta={"author": "Antonio"}))
    assert document.meta == {"author": "Antonio"}


def test_sin_run_ni_noise_no_los_inventa():
    document = from_hqc(to_hqc(hq.QuantumCircuit.bell()))
    assert document.run is None
    assert document.noise is None
    assert document.meta == {}


def test_la_posicion_es_opcional_al_leer():
    text = "harmoniq 1\ncircuit qubits 2\nh q0\ncx q0 -> q1\n"
    circuit = from_hqc(text).circuit
    assert [p.column for p in circuit.placed_gates] == [0, 1]


def test_ignora_comentarios_y_lineas_vacias():
    text = ("harmoniq 1  # cabecera\n\n"
            "circuit qubits 2\n\n"
            "h q0  # primera\n"
            "# toda la línea\n"
            "cx q0 -> q1\n")
    assert len(from_hqc(text).circuit.placed_gates) == 2


def test_el_numeral_dentro_de_comillas_no_es_comentario():
    text = 'harmoniq 1\ncircuit "a # b" qubits 1\nh q0\n'
    assert from_hqc(text).circuit.name == "a # b"


def test_cubre_el_vocabulario_que_qasm_rechaza():
    c = hq.QuantumCircuit(2)
    c.apply(hq.Gate(hq.GateKind.PHASE_DISK, [0]))
    c.apply(hq.Gate(hq.GateKind.CMULT, [0, 1]))
    back = from_hqc(to_hqc(c)).circuit
    assert [p.gate.kind for p in back.placed_gates] == [hq.GateKind.PHASE_DISK,
                                                        hq.GateKind.CMULT]
    with pytest.raises(hq.CircuitError):
        hq.to_openqasm(c)


# --- Errores ----------------------------------------------------------------


def test_exige_la_cabecera():
    with pytest.raises(HqcError) as error:
        from_hqc("circuit qubits 2\nh q0\n")
    assert "harmoniq 1" in str(error.value)


def test_rechaza_otra_version():
    with pytest.raises(HqcError) as error:
        from_hqc("harmoniq 2\ncircuit qubits 2\n")
    assert "2" in str(error.value)


def test_el_error_trae_linea():
    with pytest.raises(HqcError) as error:
        from_hqc("harmoniq 1\ncircuit qubits 2\nh q0\nnoexiste q0\n")
    assert error.value.line == 4
    assert "noexiste" in str(error.value)


def test_rechaza_clave_desconocida():
    with pytest.raises(HqcError) as error:
        from_hqc("harmoniq 1\ncircuit qubits 1\nrun shots=8 turbo=1\n")
    assert "turbo" in str(error.value)


def test_rechaza_medicion_descuadrada():
    with pytest.raises(HqcError):
        from_hqc("harmoniq 1\ncircuit qubits 2\nmeasure q0 q1 -> c0\n")


def test_rechaza_angulos_faltantes():
    with pytest.raises(HqcError) as error:
        from_hqc("harmoniq 1\ncircuit qubits 1\nry q0\n")
    assert "ángulo" in str(error.value)


def test_rechaza_archivo_vacio():
    with pytest.raises(HqcError):
        from_hqc("\n\n# nada\n")


def test_rechaza_circuito_sin_cubits():
    with pytest.raises(HqcError):
        from_hqc("harmoniq 1\ncircuit clbits 2\nh q0\n")


def test_rechaza_registro_mal_escrito():
    with pytest.raises(HqcError):
        from_hqc("harmoniq 1\ncircuit qubits 2\nh 0\n")


def test_nunca_devuelve_un_circuito_a_medias():
    text = "harmoniq 1\ncircuit qubits 2\nh q0\ncx q0 -> q1\nmal q0\n"
    with pytest.raises(HqcError):
        from_hqc(text)


# --- JSON -------------------------------------------------------------------


def test_round_trip_de_json_es_exacto():
    original = rich_circuit()
    text = to_hqc_json(original)
    back = from_hqc_json(text).circuit
    assert_same_circuit(back, original)
    assert to_hqc_json(back) == text


def test_json_usa_camel_case_y_version():
    import json
    document = json.loads(to_hqc_json(hq.QuantumCircuit.bell()))
    assert document["harmoniq"] == 1
    assert document["circuit"]["qubits"] == 2
    assert document["circuit"]["clbits"] == 2
    assert document["circuit"]["gates"][1]["kind"] == "cx"
    assert document["circuit"]["gates"][1]["controls"] == [0]
    assert document["circuit"]["measurements"][0]["clbits"] == [0, 1]


def test_json_omite_lo_vacio():
    import json
    document = json.loads(to_hqc_json(hq.QuantumCircuit(1).h(0)))
    assert "controls" not in document["circuit"]["gates"][0]
    assert "angles" not in document["circuit"]["gates"][0]
    assert "measurements" not in document["circuit"]
    assert "run" not in document and "noise" not in document


def test_las_dos_superficies_dan_el_mismo_circuito():
    original = rich_circuit()
    desde_texto = from_hqc(to_hqc(original)).circuit
    desde_json = from_hqc_json(to_hqc_json(original)).circuit
    assert_same_circuit(desde_json, desde_texto)


def test_json_rechaza_version_ajena():
    with pytest.raises(HqcError):
        from_hqc_json('{"harmoniq": 2, "circuit": {"qubits": 1, "gates": []}}')


def test_json_rechaza_documento_roto():
    with pytest.raises(HqcError):
        from_hqc_json("{no es json")
    with pytest.raises(HqcError):
        from_hqc_json('{"harmoniq": 1}')


def test_json_rechaza_compuerta_desconocida():
    with pytest.raises(HqcError):
        from_hqc_json('{"harmoniq": 1, "circuit": {"qubits": 1, "gates": ['
                      '{"kind": "turbo", "targets": [0]}]}}')


@pytest.mark.parametrize("clbits", [0, 1, 3])
def test_clbits_cero_es_cero(clbits):
    """Regresión: el lector confundía 'clbits ausente' con 'clbits 0'."""
    circuit = hq.QuantumCircuit(3, clbits=clbits)
    circuit.x(0)
    text = to_hqc(circuit)
    assert from_hqc(text).circuit.clbit_count == clbits
    assert to_hqc(from_hqc(text).circuit) == text
    data = to_hqc_json(circuit)
    assert from_hqc_json(data).circuit.clbit_count == clbits
    assert to_hqc_json(from_hqc_json(data).circuit) == data


def test_clbits_ausente_vale_qubits():
    text = "harmoniq 1\ncircuit qubits 3\n\nx       q0 @0,0\n"
    assert from_hqc(text).circuit.clbit_count == 3
