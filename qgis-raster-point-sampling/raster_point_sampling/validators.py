"""Shared, actionable input validation."""
import math
import re
from pathlib import Path


class SamplingError(RuntimeError):
    pass


class Cancelled(SamplingError):
    pass


def check_cancel(feedback):
    if feedback.isCanceled():
        raise Cancelled('Operation cancelled. No result was published.')


def positive(value):
    try:
        value = float(value)
    except (TypeError, ValueError) as exc:
        raise SamplingError('Spacing must be a positive decimal number.') from exc
    if not math.isfinite(value) or value <= 0:
        raise SamplingError('Spacing must be finite and greater than zero.')
    return value


def field_name(name):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,9}', name):
        raise SamplingError('Field name: use 1–10 ASCII letters, digits or underscores, starting with a letter.')
    if name.upper() in {'X', 'Y', 'FID', 'OGC_FID'}:
        raise SamplingError('Choose a field name other than X, Y, FID or OGC_FID.')
    return name


def output_path(value):
    p = Path(value).expanduser().absolute()
    if p.suffix.lower() != '.shp' or not p.parent.is_dir():
        raise SamplingError('Choose a .shp file in an existing writable directory.')
    if p.is_dir():
        raise SamplingError('Output path is a directory.')
    return p
