#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""Tests for checking the 'results' parameter against a step's metadata."""

import logging
import types

import pytest

import seamm
from seamm.builder import FlowchartBuildError, _check_results, results_problems
from seamm.problems import WARNING, fixes, severity
from seamm.results_check import check_results

METADATA = {
    "energy": {
        "description": "The total energy",
        "dimensionality": "scalar",
        "property": "total energy#Test#{model}",
        "type": "float",
        "units": "E_h",
    },
    "gradients": {
        "description": "The gradients",
        "dimensionality": "[natoms, 3]",
        "property": "gradients#Test#{model}",
        "type": "json",
        "units": "E_h/Å",
    },
    "iterations": {
        "description": "The number of SCF iterations",
        "dimensionality": "scalar",
        "type": "int",
    },
}


@pytest.mark.parametrize("value", [True, "yes", "Yes", "true", 1, "1"])
def test_true_means_the_metadata_name(value):
    fixed, notes, names, errors = check_results(
        {"energy": {"property": value, "table": "results", "column": "E"}}, METADATA
    )
    assert errors == [] and names == []
    assert fixed == {
        "energy": {
            "property": "total energy#Test#{model}",
            "table": "results",
            "column": "E",
        }
    }
    # True is what it means; 'yes' etc. are noted
    assert (notes == []) == (value is True)


@pytest.mark.parametrize("value", [False, "no", "", None])
def test_false_means_no_property(value):
    fixed, notes, names, errors = check_results(
        {"energy": {"property": value}}, METADATA
    )
    assert (fixed, notes, names, errors) == ({}, [], [], [])


def test_the_metadata_name_is_fine():
    results = {
        "energy": {"property": "total energy#Test#{model}"},
        "gradients": {"property": "gradients#Test#{model}"},
    }
    assert check_results(results, METADATA) == (results, [], [], [])


def test_another_name_is_reported_and_corrected_to_the_metadata_name():
    fixed, notes, names, errors = check_results(
        {"energy": {"property": "E#Test#{model}"}}, METADATA
    )
    assert fixed == {"energy": {"property": "total energy#Test#{model}"}}
    assert errors == []
    assert len(names) == 1 and "total energy#Test#{model}" in names[0]


def test_another_name_can_be_kept():
    """Older flowcharts have older names, e.g. 'surface area#MOPAC'."""
    results = {"energy": {"property": "total energy#Test"}}
    fixed, notes, names, errors = check_results(results, METADATA, keep_names=True)
    assert fixed == results
    assert len(names) == 1 and errors == []


def test_a_result_without_a_property():
    fixed, notes, names, errors = check_results(
        {"iterations": {"property": "yes", "variable": "n"}}, METADATA
    )
    assert fixed == {"iterations": {"variable": "n"}}
    assert len(errors) == 1 and "does not define one" in errors[0]


def test_unknown_results_and_fields():
    fixed, notes, names, errors = check_results(
        {"enrgy": {"property": True}, "energy": {"propety": True, "json": True}},
        METADATA,
    )
    assert fixed == {"energy": {"json": True}}
    assert len(errors) == 2
    assert "Did you mean: 'energy'" in errors[0]
    assert "Did you mean: 'property'" in errors[1]


def test_table_and_column_go_together():
    fixed, notes, names, errors = check_results(
        {"energy": {"table": "results"}, "gradients": {"column": "G"}}, METADATA
    )
    assert fixed == {}
    assert len(errors) == 2


def test_an_entry_must_be_a_dict():
    fixed, notes, names, errors = check_results({"energy": "yes"}, METADATA)
    assert fixed == {}
    assert len(errors) == 1


def _node(results):
    return types.SimpleNamespace(
        title="Energy",
        metadata={"results": METADATA},
        parameters={"results": types.SimpleNamespace(value=results)},
    )


def test_the_builder_corrects_yes():
    node = _node({})
    value = _check_results(node, {"energy": {"property": "yes"}})
    assert value == {"energy": {"property": "total energy#Test#{model}"}}


def test_the_builder_refuses_a_wrong_name():
    with pytest.raises(FlowchartBuildError, match="total energy#Test#"):
        _check_results(_node({}), {"energy": {"property": "energy"}})


def test_validate_warns_about_yes_with_a_fix():
    node = _node({"energy": {"property": "yes"}})
    (problem,) = results_problems(node, "2/")
    assert severity(problem) == WARNING
    assert "'2/Energy'" in problem
    (fix,) = fixes(problem)
    (edit,) = fix.edits
    assert edit.parameter == "results"
    assert edit.value == {"energy": {"property": "total energy#Test#{model}"}}


def test_validate_warns_about_another_name():
    """An older flowchart's names still work, so must not stop the job."""
    node = _node({"energy": {"property": "total energy#Test"}})
    (problem,) = results_problems(node)
    assert severity(problem) == WARNING
    (fix,) = fixes(problem)
    assert fix.edits[0].value == {"energy": {"property": "total energy#Test#{model}"}}


def test_validate_warns_about_what_cannot_work():
    """Older flowcharts have results a step has since renamed: not errors."""
    node = _node({"energy": {"table": "results"}, "enrgy": {"property": True}})
    (problem,) = results_problems(node)
    assert severity(problem) == WARNING
    assert len(fixes(problem)) == 1


def test_validate_is_quiet_about_good_results():
    node = _node({"energy": {"property": "total energy#Test#{model}"}})
    assert results_problems(node) == []


def test_store_results_and_properties_with_yes(capsys, tmp_path):
    """'yes' stores the energy under its name, and it is reported in the output.

    Before, the property 'yes' was unknown, nothing was stored, and because the
    energy was selected the always-stored energy was skipped too.
    """
    import molsystem

    db = molsystem.SystemDB(filename="file:results_yes?mode=memory&cache=shared")
    try:
        configuration = db.create_system().create_configuration()
        configuration.from_smiles("C")
        node = types.SimpleNamespace(
            model="HF",
            directory=str(tmp_path),
            metadata={"results": METADATA},
            parameters={
                "results": types.SimpleNamespace(
                    value={"energy": {"property": "yes"}, "gradients": {"json": True}}
                )
            },
            logger=logging.getLogger("test"),
        )
        data = {"energy": -40.0, "gradients": [[0.0, 0.0, 0.1]] * 5}
        seamm.Node.store_results(node, configuration=configuration, data=data)
        out = capsys.readouterr().out
        assert "Warning: in the results to keep" in out
        assert "total energy#Test#{model}" in out
        stored = configuration.properties.get("*")
        assert stored["total energy#Test#HF"]["value"] == -40.0

        # The gradients were selected (for JSON only), so are not a property yet;
        # store_properties stores them since nothing else does.
        assert "gradients#Test#HF" not in stored
        seamm.Node.store_properties(node, configuration, data, ["energy", "gradients"])
        stored = configuration.properties.get("*")
        assert stored["gradients#Test#HF"]["value"] == data["gradients"]
        assert stored["total energy#Test#HF"]["value"] == -40.0
    finally:
        db.close()


def test_store_results_keeps_an_older_name(tmp_path):
    """An older flowchart's property name is stored as given, as before."""
    import molsystem

    db = molsystem.SystemDB(filename="file:results_old?mode=memory&cache=shared")
    try:
        configuration = db.create_system().create_configuration()
        configuration.from_smiles("C")
        node = types.SimpleNamespace(
            model="HF",
            directory=str(tmp_path),
            metadata={"results": METADATA},
            parameters={
                "results": types.SimpleNamespace(
                    value={"energy": {"property": "total energy#Test"}}
                )
            },
            logger=logging.getLogger("test"),
        )
        seamm.Node.store_results(
            node, configuration=configuration, data={"energy": -40.0}
        )
        stored = configuration.properties.get("*")
        assert stored["total energy#Test"]["value"] == -40.0
        assert configuration.properties.units("total energy#Test") == "E_h"
    finally:
        db.close()
