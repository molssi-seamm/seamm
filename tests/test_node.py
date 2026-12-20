# -*- coding: utf-8 -*-

"""Tests for seamm.Node helpers that don't need a full flowchart."""

import logging
from pathlib import Path

import types

import pytest

import seamm


class _Chain:
    """Minimal stand-in exposing previous(), to exercise previous_nodes()."""

    def __init__(self, prev):
        self._prev = prev

    def previous(self):
        return self._prev


class _A(_Chain):
    pass


class _B(_Chain):
    pass


def test_previous_nodes_order():
    a = _A(None)
    b = _B(a)
    c = _A(b)
    # previous_nodes only uses previous(); call it with our stand-in as self.
    assert seamm.Node.previous_nodes(c) == [b, a]
    assert seamm.Node.previous_nodes(a) == []


def test_previous_nodes_type_filter():
    a = _A(None)
    b = _B(a)
    c = _A(b)
    assert seamm.Node.previous_nodes(c, _A) == [a]
    assert seamm.Node.previous_nodes(c, _B) == [b]
    assert seamm.Node.previous_nodes(c, (_A, _B)) == [b, a]


class _FakeNode:
    """Minimal stand-in exposing what file_path needs, including the real
    _parse_job_reference/_other_job_path (file_path calls them via
    'self.', so a fake needs them bound too)."""

    _parse_job_reference = staticmethod(seamm.Node._parse_job_reference)
    _other_job_path = seamm.Node._other_job_path
    job_file = seamm.Node.job_file

    def __init__(self, wd, job_path, root=None):
        """``root``: the step directories' root, when not the job's directory
        (an iteration of a parallel loop)."""
        self.wd = wd
        self.job_path = job_path
        self.flowchart = types.SimpleNamespace(
            root_directory=str(job_path if root is None else root),
            job_directory=str(job_path),
            job_read_directories=[],
        )


# ---------------------------------------------------------------------
# _parse_job_reference (staticmethod -- no fake node needed)
# ---------------------------------------------------------------------
def test_parse_job_reference_none_for_plain_string():
    assert seamm.Node._parse_job_reference("plain/path") is None


def test_parse_job_reference_shorthand():
    assert seamm.Node._parse_job_reference("job:xyz") == (None, "xyz")


def test_parse_job_reference_this_job_full_form():
    assert seamm.Node._parse_job_reference("job:///xyz") == (None, "xyz")


def test_parse_job_reference_other_job():
    assert seamm.Node._parse_job_reference("job://53/xyz") == (53, "xyz")


def test_parse_job_reference_malformed_single_slash():
    with pytest.raises(ValueError, match="Malformed"):
        seamm.Node._parse_job_reference("job:/xyz")


def test_parse_job_reference_malformed_no_tail():
    with pytest.raises(ValueError, match="Malformed"):
        seamm.Node._parse_job_reference("job://53")


def test_parse_job_reference_malformed_job_number():
    with pytest.raises(ValueError, match="not a job number"):
        seamm.Node._parse_job_reference("job://abc/xyz")


# ---------------------------------------------------------------------
# file_path
# ---------------------------------------------------------------------
def test_file_path_relative(tmp_path):
    node = _FakeNode(wd=tmp_path / "3", job_path=tmp_path)
    assert seamm.Node.file_path(node, "foo.txt") == tmp_path / "3" / "foo.txt"


def test_file_path_relative_to_override(tmp_path):
    node = _FakeNode(wd=tmp_path / "3", job_path=tmp_path)
    other = tmp_path / "other"
    result = seamm.Node.file_path(node, "foo.txt", relative_to=other)
    assert result == other / "foo.txt"


def test_file_path_absolute_used_as_is(tmp_path):
    """No sandboxing -- an absolute path is honored as-is, e.g. to gather
    results into a folder in the user's home directory."""
    node = _FakeNode(wd=tmp_path / "3", job_path=tmp_path)
    somewhere = tmp_path.parent / "elsewhere" / "foo.txt"
    assert seamm.Node.file_path(node, str(somewhere)) == somewhere


def test_file_path_tilde_expanded(tmp_path):
    node = _FakeNode(wd=tmp_path / "3", job_path=tmp_path)
    result = seamm.Node.file_path(node, "~/foo.txt")
    assert result == Path("~/foo.txt").expanduser()


def test_file_path_job_shorthand_and_full_form(tmp_path):
    node = _FakeNode(wd=tmp_path / "3", job_path=tmp_path)
    assert seamm.Node.file_path(node, "job:foo.txt") == tmp_path / "foo.txt"
    assert seamm.Node.file_path(node, "job:///foo.txt") == tmp_path / "foo.txt"


def test_file_path_other_job_requires_read_only(tmp_path):
    jobs_root = tmp_path / "Jobs"
    other_job = jobs_root / "projects" / "default" / "Job_000053"
    other_job.mkdir(parents=True)
    this_job = jobs_root / "projects" / "default" / "Job_000001"
    this_job.mkdir(parents=True)
    node = _FakeNode(wd=this_job / "3", job_path=this_job)

    with pytest.raises(ValueError, match="read_only"):
        seamm.Node.file_path(node, "job://53/foo.txt")

    result = seamm.Node.file_path(node, "job://53/foo.txt", read_only=True)
    assert result == other_job / "foo.txt"


# ---------------------------------------------------------------------
# _other_job_path
# ---------------------------------------------------------------------
def test_other_job_path_not_found(tmp_path):
    jobs_root = tmp_path / "Jobs"
    this_job = jobs_root / "projects" / "default" / "Job_000001"
    this_job.mkdir(parents=True)
    node = _FakeNode(wd=this_job / "3", job_path=this_job)
    with pytest.raises(ValueError, match="Could not find job"):
        seamm.Node._other_job_path(node, 999)


def test_other_job_path_requires_jobs_root(tmp_path):
    this_job = tmp_path / "somewhere" / "else" / "Job_000001"
    this_job.mkdir(parents=True)
    node = _FakeNode(wd=this_job / "3", job_path=this_job)
    with pytest.raises(ValueError, match="Jobs"):
        seamm.Node._other_job_path(node, 5)


# ---------------------------------------------------------------------
# model setter -- collapsing '/' in the method onto '-', keeping the
# method/basis separator as the last '/'.
# ---------------------------------------------------------------------
class _FakeModelNode:
    """Exposes the real model property on a bare object."""

    model = seamm.Node.model

    def __init__(self):
        self._model = None


def test_model_setter_no_slash_unchanged():
    node = _FakeModelNode()
    node.model = "PM7"
    assert node.model == "PM7"


def test_model_setter_single_slash_unchanged():
    node = _FakeModelNode()
    node.model = "mp2/6-31g"
    assert node.model == "mp2/6-31g"


def test_model_setter_collapses_slash_in_method():
    node = _FakeModelNode()
    node.model = "REVDSD-PBEP86-D4/2021/def2-QZVPP"
    assert node.model == "REVDSD-PBEP86-D4-2021/def2-QZVPP"


def test_model_setter_none_unchanged():
    node = _FakeModelNode()
    node.model = None
    assert node.model is None


class _FakeParameter:
    """Stand-in for a seamm.Parameter, which just holds the results dict."""

    def __init__(self, value):
        self.value = value


class _FakeProperties:
    """Minimal stand-in for molsystem's properties, with settable units."""

    def __init__(self, units):
        self._units = units
        self.values = {}

    def exists(self, name):
        return name in self._units

    def units(self, name):
        return self._units[name]

    def put(self, name, value):
        self.values[name] = value


class _FakeConfiguration:
    def __init__(self, properties):
        self.properties = properties


class _FakeResultsNode:
    """Just enough of a Node to call store_results() on."""

    metadata = {
        "results": {
            "T,inefficiency": {
                "description": "statistical inefficiency of the temperature",
                "dimensionality": "scalar",
                "property": "temperature, inefficiency#LAMMPS#{model}",
                "type": "float",
                "units": "",
            },
            "stress,inefficiency": {
                "description": "statistical inefficiency of the stress",
                "dimensionality": "[6]",
                "property": "stress, inefficiency#LAMMPS#{model}",
                "type": "json",
                "units": "",
            },
            "T": {
                "description": "temperature",
                "dimensionality": "scalar",
                "property": "temperature#LAMMPS#{model}",
                "type": "float",
                "units": "K",
            },
        }
    }

    def __init__(self, results):
        self.parameters = {"results": _FakeParameter(results)}
        self.model = "oplsaa+"
        self.logger = logging.getLogger("test")


def test_store_results_dimensionless_units_stored_as_null():
    """Properties read from e.g. an SDF may have NULL units.

    Those must compare equal to the "" in the step's metadata rather than being
    handed to Pint, which raises. See the temperature/stress "inefficiency"
    properties of the LAMMPS step.
    """
    results = {
        "T,inefficiency": {"property": "temperature, inefficiency#LAMMPS#{model}"},
        "stress,inefficiency": {"property": "stress, inefficiency#LAMMPS#{model}"},
    }
    properties = _FakeProperties(
        {
            "temperature, inefficiency#LAMMPS#oplsaa+": None,
            "stress, inefficiency#LAMMPS#oplsaa+": None,
        }
    )
    node = _FakeResultsNode(results)
    data = {
        "T,inefficiency": 3.5,
        "stress,inefficiency": [1.0, 2.0, 3.0, 0.0, 0.0, 0.0],
    }

    seamm.Node.store_results(
        node, configuration=_FakeConfiguration(properties), data=data
    )

    assert properties.values == {
        "temperature, inefficiency#LAMMPS#oplsaa+": 3.5,
        "stress, inefficiency#LAMMPS#oplsaa+": [1.0, 2.0, 3.0, 0.0, 0.0, 0.0],
    }


def test_store_results_still_converts_units():
    """The normalization must not break a real unit conversion."""
    results = {"T": {"property": "temperature#LAMMPS#{model}"}}
    properties = _FakeProperties({"temperature#LAMMPS#oplsaa+": "degC"})
    node = _FakeResultsNode(results)

    seamm.Node.store_results(
        node, configuration=_FakeConfiguration(properties), data={"T": 298.15}
    )

    assert properties.values["temperature#LAMMPS#oplsaa+"] == pytest.approx(25.0)


def test_job_file_falls_back_to_the_jobs_directory(tmp_path):
    """An iteration of a parallel loop reads the job's files it has not written."""
    evaluator = tmp_path / "3" / "iter_1" / "_evaluator"
    evaluator.mkdir(parents=True)
    (tmp_path / "input.sdf").write_text("job")
    node = _FakeNode(
        wd=tmp_path / "3" / "iter_1" / "1", job_path=evaluator, root=tmp_path
    )
    assert seamm.Node.file_path(node, "job:input.sdf", read_only=True) == (
        tmp_path / "input.sdf"
    )
    # Writing goes to the iteration's own directory
    assert seamm.Node.file_path(node, "job:input.sdf") == evaluator / "input.sdf"
    # Once it has its own, it reads that
    (evaluator / "input.sdf").write_text("mine")
    assert seamm.Node.file_path(node, "job:input.sdf", read_only=True) == (
        evaluator / "input.sdf"
    )


def test_job_file_nested_iterations(tmp_path):
    """An iteration of a loop nested in an iteration reads its parent's files."""
    outer = tmp_path / "3" / "iter_1" / "_evaluator"
    inner = tmp_path / "3" / "iter_1" / "2" / "iter_1" / "_evaluator"
    inner.mkdir(parents=True)
    outer.mkdir(parents=True, exist_ok=True)
    (outer / "made.sdf").write_text("outer")
    (tmp_path / "made.sdf").write_text("job")
    node = _FakeNode(wd=inner.parent / "1", job_path=inner, root=tmp_path)
    node.flowchart.job_read_directories = [str(outer), str(tmp_path)]
    assert node.job_file("made.sdf") == outer / "made.sdf"


def test_job_path_of_a_flowchart_without_job_directory(tmp_path):
    """Older flowchart objects (and test fakes) have only root_directory."""
    node = _FakeNode(wd=tmp_path / "1", job_path=tmp_path)
    node.flowchart = types.SimpleNamespace(root_directory=str(tmp_path))
    assert seamm.Node.job_path.fget(node) == tmp_path


def test_store_calculation_record():
    """The fingerprints of a calculation are stored with its results."""
    import molsystem
    from seamm_util.fingerprint import calculation_record

    db = molsystem.SystemDB(filename="file:seamm_db?mode=memory&cache=shared")
    try:
        configuration = db.create_system().create_configuration()
        configuration.from_smiles("C")
        record = calculation_record(
            "ORCA", "6.1.1", {"orca.inp": "! B3LYP"}, element_blocks={"H": "S 1"}
        )
        node = types.SimpleNamespace(model="B3LYP/def2-SVP")
        seamm.Node.store_calculation_record(node, configuration, "ORCA", record)
        properties = configuration.properties
        key = "ORCA#B3LYP/def2-SVP"
        assert properties.get(f"settings fingerprint#{key}")[
            f"settings fingerprint#{key}"
        ]["value"] == (record["fingerprint"])
        stored = properties.get(f"calculation#{key}")[f"calculation#{key}"]["value"]
        assert stored["version"] == "6.1.1"
        assert stored["fingerprint"] == record["fingerprint"]
        elements = properties.get(f"element fingerprints#{key}")
        assert elements[f"element fingerprints#{key}"]["value"] == (
            record["element fingerprints"]
        )

        seamm.Node.store_calculation_record(
            node, configuration, "ORCA", record, kind="frequency", model="HF/STO-3G"
        )
        name = "frequency fingerprint#ORCA#HF/STO-3G"
        assert properties.get(name)[name]["value"] == record["fingerprint"]
        with pytest.raises(ValueError):
            seamm.Node.store_calculation_record(
                node, configuration, "ORCA", record, kind="hessian"
            )
    finally:
        db.close()


def test_store_properties():
    """Results are stored as properties whether or not they were selected."""
    import molsystem

    db = molsystem.SystemDB(filename="file:seamm_db?mode=memory&cache=shared")
    try:
        configuration = db.create_system().create_configuration()
        configuration.from_smiles("C")
        metadata = {
            "results": {
                "energy": {
                    "property": "total energy#Test#{model}",
                    "dimensionality": "scalar",
                    "units": "E_h",
                },
                "ZPE": {
                    "property": "ZPE#Test#{model}",
                    "dimensionality": "scalar",
                    "units": "E_h",
                },
                "picked": {
                    "property": "total energy#Other#{model}",
                    "dimensionality": "scalar",
                    "units": "E_h",
                },
            }
        }
        properties = configuration.properties
        properties.add("ZPE#Test#HF", _type="float", units="kJ/mol")
        node = types.SimpleNamespace(
            model="HF",
            metadata=metadata,
            parameters={
                "results": types.SimpleNamespace(
                    value={
                        "picked": {"property": "total energy#Other#{model}"},
                        "ZPE": {"table": "results", "column": "ZPE"},
                    }
                )
            },
            logger=logging.getLogger("test"),
        )
        data = {"energy": -40.0, "ZPE": 0.01, "picked": -1.0, "missing": None}
        seamm.Node.store_properties(
            node, configuration, data, ["energy", "ZPE", "picked", "missing", "x"]
        )
        stored = properties.get("*")
        assert stored["total energy#Test#HF"]["value"] == -40.0
        # converted to the property's units; selected, but only for a table, so
        # stored here as nothing else stores the property
        assert stored["ZPE#Test#HF"]["value"] == pytest.approx(26.255, abs=1e-3)
        # results selected as properties are left to store_results()
        assert "total energy#Other#HF" not in stored
    finally:
        db.close()


def test_file_path_other_job_archived_file_is_copied_here(tmp_path):
    """A file of another job archived in a loop's seamm_iterations.zip is copied
    into this job (job_refs/<n>/), never written into the other job."""
    import zipfile

    jobs_root = tmp_path / "Jobs"
    this_job = jobs_root / "projects" / "default" / "Job_000001"
    this_job.mkdir(parents=True)
    other = jobs_root / "projects" / "other" / "Job_000005"
    (other / "7").mkdir(parents=True)
    with zipfile.ZipFile(other / "7" / "seamm_iterations.zip", "w") as z:
        z.writestr("iter_2/final.sdf", "archived\n")
    (other / "structure.sdf").write_text("on disk\n")
    node = _FakeNode(wd=this_job / "3", job_path=this_job)

    path = seamm.Node.file_path(node, "job://5/structure.sdf", read_only=True)
    assert path == other / "structure.sdf"

    path = seamm.Node.file_path(node, "job://5/7/iter_2/final.sdf", read_only=True)
    assert path == this_job / "job_refs" / "5" / "7" / "iter_2" / "final.sdf"
    assert path.read_text() == "archived\n"
    assert sorted(p.name for p in (other / "7").iterdir()) == ["seamm_iterations.zip"]

    missing = seamm.Node.file_path(node, "job://5/7/iter_9/x.sdf", read_only=True)
    assert missing == other / "7" / "iter_9" / "x.sdf"
    assert not missing.exists()
