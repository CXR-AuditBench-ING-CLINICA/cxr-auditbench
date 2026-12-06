"""Audit a SafeTensors file and compare an independently obtained tensor inventory."""
import argparse
import hashlib
import json
from math import prod
from pathlib import Path
import struct


ORIGINAL_SHA = {
    "mimic_ch":"23b13a04459684ffa41247d068207a7657b4e1b4dec2b02431f5026bd75b1189",
    "mimic_nb":"a15dc8e9d0880d7b8184b450f03c5c0204897fa0d9ac3a3a5c638038028a65e5",
}
WIDTHS = {"BOOL":1,"U8":1,"I8":1,"F16":2,"BF16":2,"U16":2,"I16":2,"F32":4,"I32":4,
          "U32":4,"F64":8,"I64":8,"U64":8}


def unique_pairs(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate tensor metadata field.")
        result[key]=value
    return result


def inspect_tensor_file(path):
    path = Path(path)
    if path.is_symlink() or path.suffix != ".safetensors" or not path.is_file() or path.stat().st_size > 256*1024**2:
        raise ValueError("Provide a bounded regular SafeTensors file.")
    payload = path.read_bytes()
    header_length, = struct.unpack("<Q",payload[:8])
    if not 2 <= header_length <= min(len(payload)-8, 4*1024**2):
        raise ValueError("Invalid SafeTensors header length.")
    index = json.loads(payload[8:8+header_length],object_pairs_hook=unique_pairs)
    body = memoryview(payload)[8+header_length:]
    inventory, occupied = {}, []
    for name,row in index.items():
        if name == "__metadata__":
            continue
        if set(row) != {"dtype","shape","data_offsets"} or row["dtype"] not in WIDTHS:
            raise ValueError("Unsupported tensor metadata.")
        shape = row["shape"]
        if not isinstance(shape,list) or len(shape)>8 or any(type(n) is not int or n<0 for n in shape):
            raise ValueError("Invalid tensor shape.")
        start,end = row["data_offsets"]
        if (type(start) is not int or type(end) is not int or not 0<=start<=end<=len(body)
                or end-start != prod(shape)*WIDTHS[row["dtype"]]):
            raise ValueError("Tensor shape, dtype and byte extent disagree.")
        occupied.append((start,end))
        inventory[name] = dict(dtype=row["dtype"],shape=shape,sha256=hashlib.sha256(body[start:end]).hexdigest())
    cursor = 0
    for low,high in sorted(occupied):
        if low != cursor:
            raise ValueError("Tensor data contains overlapping extents or gaps.")
        cursor = high
    if cursor != len(body) or not inventory:
        raise ValueError("Incomplete tensor payload.")
    return {"sha256":hashlib.sha256(payload).hexdigest(),"tensors":inventory}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights",type=Path)
    parser.add_argument("--variant",choices=ORIGINAL_SHA,required=True)
    parser.add_argument("--independent-inventory",type=Path,required=True)
    parser.add_argument("--approved-inventory-sha256",required=True)
    args = parser.parse_args()
    raw = args.independent_inventory.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=args.approved_inventory_sha256:
        raise ValueError("The independently approved inventory digest differs.")
    expected = json.loads(raw,object_pairs_hook=unique_pairs)
    if expected["original_sha256"] != ORIGINAL_SHA[args.variant]:
        raise ValueError("Independent inventory refers to a different original checkpoint.")
    actual = inspect_tensor_file(args.weights)
    if actual["tensors"] != expected["tensors"]:
        raise ValueError("Independent tensor name, shape, dtype or value digest differs.")
    print(json.dumps({"status":"verified_against_supplied_independent_inventory","variant":args.variant,
                      "original_sha256":expected["original_sha256"],"tensor_file_sha256":actual["sha256"],
                      "tensor_count":len(actual["tensors"]),"inventory_sha256":args.approved_inventory_sha256},indent=2))


if __name__ == "__main__":
    main()
