# -*- coding: utf-8 -*-
"""Checking the 'results' parameter of a step against the step's metadata.

The 'results' parameter says which of a step's results to keep, and where: as a
property of the configuration, in a variable, in a table, or in the JSON results. The
editor writes it from checkboxes, so it is always well formed there; a flowchart built
from a spec, by a script or by hand can hold anything. A value the step cannot use was
skipped quietly when the job ran, e.g. ``property: yes`` stored no energy at all.

:func:`check_results` checks the value and returns a corrected copy:

* ``property`` must be the name in the step's metadata, which is what the editor's
  checkbox writes. ``True`` (or 'yes') means that name, ``False`` (or 'no') means do
  not store the property. Any other name is reported, and corrected to the
  metadata's unless ``keep_names`` -- older flowcharts have older names.
* A table needs a column, and a column a table.
* Fields other than property, table, column, variable, units and json, and results
  the step does not have, are errors and are dropped from the corrected copy.
"""

#: The fields of an entry in the 'results' parameter
FIELDS = ("property", "table", "column", "variable", "units", "json")

_TRUE = ("yes", "true", "y", "on", "1")
_FALSE = ("no", "false", "n", "off", "0", "")


def _close(name, names, n=3):
    """The names closest to ``name``, for error messages."""
    import difflib

    return difflib.get_close_matches(str(name), list(names), n=n, cutoff=0.5)


def check_results(results, metadata, keep_names=False):
    """Check the value of a step's 'results' parameter.

    Parameters
    ----------
    results : dict
        The value of the 'results' parameter: the results to keep, each a dict of
        where to keep it.
    metadata : dict
        The step's ``metadata["results"]``.
    keep_names : bool, optional
        Keep a property name other than the metadata's in ``fixed``, rather than
        correcting it. Older flowcharts have older names, e.g. 'surface
        area#MOPAC' rather than 'surface area#MOPAC#{model}', which still work.

    Returns
    -------
    fixed : dict
        The value with every problem corrected: the property name the metadata
        gives, and entries or fields the step cannot use left out.
    notes : [str]
        Values understood and corrected, such as ``property: yes``. Not errors.
    names : [str]
        Property names other than the metadata's, e.g. from an older version of
        the step: wrong in a new flowchart, but an older one still works.
    errors : [str]
        Values that are wrong.
    """
    fixed = {}
    notes = []
    names = []
    errors = []
    if not isinstance(results, dict):
        return results, notes, names, errors
    for key, entry in results.items():
        if key not in metadata:
            text = f"'{key}' is not a result of this step"
            close = _close(key, metadata.keys())
            if close:
                text += ". Did you mean: " + ", ".join(repr(c) for c in close) + "?"
            errors.append(text)
            continue
        if not isinstance(entry, dict):
            errors.append(
                f"The result '{key}' needs a dict of where to keep it, e.g. "
                f"{{'property': True}}, not {entry!r}"
            )
            continue
        result_metadata = metadata[key]
        name = result_metadata.get("property")
        entry = dict(entry)
        for field in [f for f in entry if f not in FIELDS]:
            text = f"The result '{key}' has no field '{field}'"
            close = _close(field, FIELDS)
            if close:
                text += ". Did you mean: " + ", ".join(repr(c) for c in close) + "?"
            else:
                text += "; the fields are " + ", ".join(FIELDS)
            errors.append(text)
            del entry[field]

        if "property" in entry:
            value = entry["property"]
            text = str(value).strip().lower() if not isinstance(value, bool) else ""
            if value is True or text in _TRUE:
                if name is None:
                    errors.append(
                        f"The result '{key}' cannot be stored as a property: the "
                        "step does not define one for it"
                    )
                    del entry["property"]
                else:
                    if value is not True:
                        notes.append(
                            f"The property of '{key}' is '{name}' (given as {value!r})"
                        )
                    entry["property"] = name
            elif value is False or value is None or text in _FALSE:
                del entry["property"]
            elif name is None:
                errors.append(
                    f"The result '{key}' cannot be stored as a property: the step "
                    "does not define one for it"
                )
                del entry["property"]
            elif value != name:
                names.append(
                    f"The property of '{key}' should be '{name}' (or True), not "
                    f"{value!r}"
                )
                if not keep_names:
                    entry["property"] = name

        if "table" in entry and "column" not in entry:
            errors.append(f"The result '{key}' gives a table but no column")
            del entry["table"]
        elif "column" in entry and "table" not in entry:
            errors.append(f"The result '{key}' gives a column but no table")
            del entry["column"]

        if len(entry) > 0:
            fixed[key] = entry
    return fixed, notes, names, errors
