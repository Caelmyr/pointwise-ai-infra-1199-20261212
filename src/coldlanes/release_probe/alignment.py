"""Split and shift transformations used by invariant probes."""
from dataclasses import replace
from decimal import Decimal


def partition(records, sizes):
    values = list(records)
    result = []
    position = 0
    for size in sizes:
        if size < 0:
            raise ValueError("partition size must be nonnegative")
        result.append(tuple(values[position:position + size]))
        position += size
    if position < len(values):
        result.append(tuple(values[position:]))
    return tuple(result)


def flatten(parts):
    return tuple(record for part in parts for record in part)


def shift_pair(record, reference_shift=Decimal(0), logger_shift=Decimal(0)):
    return replace(
        record,
        reference_c=(
            None if record.reference_c is None
            else record.reference_c + reference_shift
        ),
        logger_c=(
            None if record.logger_c is None
            else record.logger_c + logger_shift
        ),
    )


def common_shift(records, amount=Decimal("100")):
    return tuple(shift_pair(record, amount, amount) for record in records)


def cross_probe(records, amount=Decimal("100")):
    moved = common_shift(records, amount)
    paired_differences = {
        record.pair_id: record.difference for record in records
    }
    moved_differences = {
        record.pair_id: record.difference for record in moved
    }
    return paired_differences == moved_differences

