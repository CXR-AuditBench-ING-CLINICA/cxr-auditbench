"""Extract the two hash-pinned XRV archives by interpreting legacy data records only.

Never imports pickle, resolves serialized globals, constructs serialized objects,
or calls torch.load. Intended solely for the known SHA-256 archives below.
"""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import argparse
import json
from math import prod
from pathlib import Path
import pickletools
import re
import struct

APPROVED = {
    "mimic_ch": "23b13a04459684ffa41247d068207a7657b4e1b4dec2b02431f5026bd75b1189",
    "mimic_nb": "a15dc8e9d0880d7b8184b450f03c5c0204897fa0d9ac3a3a5c638038028a65e5",
}
MODULES = {
    "torchxrayvision.models DenseNet", "torchxrayvision.models _DenseBlock",
    "torchxrayvision.models _DenseLayer", "torchxrayvision.models _Transition",
    "torch.nn.modules.container Sequential", "torch.nn.modules.conv Conv2d",
    "torch.nn.modules.batchnorm BatchNorm2d", "torch.nn.modules.activation ReLU",
    "torch.nn.modules.pooling MaxPool2d", "torch.nn.modules.pooling AvgPool2d",
    "torch.nn.modules.linear Linear",
}
STORAGE = {"torch FloatStorage": ("F32",4), "torch LongStorage": ("I64",8)}
GLOBALS = MODULES | STORAGE.keys() | {"collections OrderedDict", "torch._utils _rebuild_tensor_v2",
                                        "torch._utils _rebuild_parameter"}


@dataclass
class Node:
    name: str
    state: dict | None = None


@dataclass(frozen=True)
class StoreRef:
    key: str
    dtype: str
    width: int
    count: int


@dataclass(frozen=True)
class TensorRef:
    storage: StoreRef
    offset: int
    shape: tuple
    stride: tuple


def require(ok, message):
    if not ok:
        raise ValueError(message)


def section(stream, stores, ops_seen):
    stack, memo, marks = [], {}, []
    for operation,arg,_ in pickletools.genops(stream):
        op = operation.name
        ops_seen[op] += 1
        require(sum(ops_seen.values()) < 100000, "Unexpected opcode count.")
        if op == "PROTO":
            require(arg == 2, "Unexpected protocol.")
        elif op in ("LONG1","BININT1","BININT2","BININT","BINUNICODE","BINFLOAT"):
            stack.append(arg)
        elif op in ("NONE","NEWTRUE","NEWFALSE"):
            stack.append({"NONE":None,"NEWTRUE":True,"NEWFALSE":False}[op])
        elif op == "EMPTY_LIST":
            stack.append([])
        elif op == "EMPTY_DICT":
            stack.append({})
        elif op == "EMPTY_TUPLE":
            stack.append(())
        elif op == "MARK":
            marks.append(len(stack))
        elif op in ("BINPUT","LONG_BINPUT"):
            memo[arg] = stack[-1]
        elif op in ("BINGET","LONG_BINGET"):
            stack.append(memo[arg])
        elif op in ("TUPLE1","TUPLE2","TUPLE3"):
            n = int(op[-1])
            value = tuple(stack[-n:])
            del stack[-n:]
            stack.append(value)
        elif op in ("TUPLE","SETITEMS","APPENDS"):
            mark = marks.pop()
            values = stack[mark:]
            del stack[mark:]
            if op == "TUPLE":
                stack.append(tuple(values))
            elif op == "APPENDS":
                require(type(stack[-1]) is list, "Invalid list.")
                stack[-1].extend(values)
            else:
                require(type(stack[-1]) is dict and len(values)%2 == 0, "Invalid map.")
                for key,value in zip(values[::2],values[1::2]):
                    require(type(key) in (int,str) and key not in stack[-1], "Invalid mapping key.")
                    stack[-1][key] = value
        elif op == "GLOBAL":
            require(arg in GLOBALS, "Unrecognized symbolic global.")
            stack.append(("symbol",arg))
        elif op == "NEWOBJ":
            args = stack.pop()
            _,name = stack.pop()
            require(name in MODULES and args == (), "Unsupported symbolic object.")
            stack.append(Node(name))
        elif op == "BUILD":
            state = stack.pop()
            node = stack[-1]
            require(type(node) is Node and node.state is None and type(state) is dict, "Invalid symbolic module state.")
            node.state = state
        elif op == "BINPERSID":
            persistent = stack.pop()
            if len(persistent) == 4 and persistent[0] == "module":
                _, token, path, source = persistent
                require(token[0]=="symbol" and token[1] in MODULES and
                        (path is None or type(path) is str) and (source is None or type(source) is str),
                        "Invalid embedded class declaration.")
                # Embedded source is ignored; the class token remains data.
                stack.append(token)
                continue
            kind, tag, key, device, count, view = persistent
            require(kind=="storage" and tag[0]=="symbol" and tag[1] in STORAGE and
                    type(key) is str and key.isdigit() and device=="cpu" and
                    type(count) is int and 0 <= count <= 8000000 and view is None, "Unsupported storage declaration.")
            ref = StoreRef(key,*STORAGE[tag[1]],count)
            require(stores.setdefault(key,ref)==ref,"Inconsistent storage record.")
            stack.append(ref)
        elif op == "REDUCE":
            payload = stack.pop()
            tag,name = stack.pop()
            require(tag=="symbol" and type(payload) is tuple, "Malformed symbolic reduction.")
            if name == "collections OrderedDict":
                require(not payload, "Unexpected nonempty ordered map.")
                stack.append({})
            elif name == "torch._utils _rebuild_tensor_v2":
                store,offset,shape,stride,gradient,hooks = payload
                require(type(store) is StoreRef and type(offset) is int and offset >= 0 and
                        type(shape) is tuple and type(stride) is tuple and len(shape)==len(stride)<=4 and
                        all(type(n) is int and n>0 for n in shape) and type(gradient) is bool and hooks=={},
                        "Unsupported tensor metadata.")
                expected_stride = tuple(prod(shape[i+1:]) for i in range(len(shape)))
                require(stride==expected_stride and offset+prod(shape)<=store.count,"Tensor view not contiguous or out of range.")
                stack.append(TensorRef(store,offset,shape,stride))
            elif name == "torch._utils _rebuild_parameter":
                tensor, gradient, hooks = payload
                require(type(tensor) is TensorRef and type(gradient) is bool and hooks=={},"Invalid parameter record.")
                stack.append(tensor)
            else:
                raise ValueError("Unrecognized symbolic reduction.")
        elif op == "STOP":
            require(len(stack)==1 and not marks, "Invalid section extent.")
            return stack[0]
        else:
            raise ValueError("Unsupported archive opcode: " + op)
    raise ValueError("Truncated section.")


def walk(node,path="",seen=None):
    if seen is None:
        seen=set()
    require(type(node) is Node and type(node.state) is dict and id(node) not in seen,"Invalid or shared module tree.")
    seen.add(id(node))
    for key in ("_parameters","_buffers"):
        mapping=node.state[key]
        require(type(mapping) is dict,"Invalid tensor table.")
        for name,tensor in mapping.items():
            require(type(name) is str and re.fullmatch("[a-zA-Z0-9_]+",name) is not None,"Unsafe name.")
            if tensor is not None:
                require(type(tensor) is TensorRef,"Unexpected tensor descriptor.")
                yield path+name,tensor
    for name,child in node.state["_modules"].items():
        require(type(name) is str and re.fullmatch("[a-zA-Z0-9_]+",name) is not None,"Unsafe module name.")
        yield from walk(child,path+name+".",seen)


def export(original,variant,destination,evidence):
    require(original.is_file() and not original.is_symlink() and original.stat().st_size<32*1024**2,
            "Unexpected input type or size.")
    raw=original.read_bytes()
    original_digest=sha256(raw).hexdigest()
    require(original_digest==APPROVED[variant],"Checkpoint differs from publisher-pinned bytes.")
    stream=BytesIO(raw)
    stores={}
    ops=Counter()
    require(section(stream,stores,ops)==0x1950a86a20f9469cfc6c,"Legacy magic mismatch.")
    require(section(stream,stores,ops)==1001,"Legacy storage version mismatch.")
    sys=section(stream,stores,ops)
    require(sys["little_endian"] is True and sys["protocol_version"]==1001,"Unsupported legacy system layout.")
    root=section(stream,stores,ops)
    require(root.name=="torchxrayvision.models DenseNet","Architecture does not match the admitted family.")
    order=section(stream,stores,ops)
    require(len(order)==len(stores) and set(order)==set(stores),"Storage inventory differs.")
    source_offsets={}
    for key in order:
        store=stores[key]
        size,=struct.unpack("<Q",stream.read(8))
        require(size==store.count,"Storage byte count mismatch.")
        source_offsets[key]=stream.tell()
        stream.seek(store.count*store.width,1)
    require(stream.tell()==len(raw),"Trailing or truncated storage bytes.")
    tensors=list(walk(root))
    require(len(tensors)==len({name for name,_ in tensors}) and len(tensors)>700,"Incomplete architecture inventory.")
    # Older torchvision used norm.1/relu.1/conv.1. The reviewed XRV
    # architecture names these submodules norm1/relu1/conv1.
    canonical_names = lambda name: re.sub(r"(denselayer\d+\.(?:norm|relu|conv))\.([12])\.",r"\1\2.",name)
    table, proof, payloads={}, {}, []
    offset=0
    for native,tensor in sorted(tensors):
        name=canonical_names(native)
        require(name not in table,"Canonical tensor-name collision.")
        store=tensor.storage
        start=source_offsets[store.key]+tensor.offset*store.width
        length=prod(tensor.shape)*store.width
        blob=raw[start:start+length]
        require(len(blob)==length,"Truncated tensor.")
        table[name]={"dtype":store.dtype,"shape":list(tensor.shape),"data_offsets":[offset,offset+length]}
        proof[name]={"native_name":native,"dtype":store.dtype,"shape":list(tensor.shape),
                     "source_offset":start,"bytes":length,"sha256":sha256(blob).hexdigest()}
        payloads.append(blob)
        offset+=length
    header=json.dumps(table,separators=(",",":")).encode()
    header+=b" "*((-len(header))%8)
    with destination.open("xb") as output:
        output.write(struct.pack("<Q",len(header)))
        output.write(header)
        output.writelines(payloads)
    with evidence.open("x",encoding="utf8") as output:
        json.dump({"variant":variant,"original_sha256":original_digest,
                   "output_sha256":sha256(destination.read_bytes()).hexdigest(),
                   "tensor_count":len(table),"storage_count":len(stores),"tensors":proof,
                   "admission_method":"static symbolic records and direct little-endian byte spans",
                   "archive_opcode_counts":dict(ops)},output,indent=2)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant",choices=APPROVED)
    for name in ("original","destination","evidence"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    export(args.original,args.variant,args.destination,args.evidence)
