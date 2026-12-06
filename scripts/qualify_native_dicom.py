import hashlib
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, SecondaryCaptureImageStorage, generate_uid

from cxr_auditbench.adapters.dicom_acquisition import DicomAcquisitionError, read_native_dicom

def build(path, photo, malformed=False):
    meta=FileMetaDataset()
    meta.TransferSyntaxUID=ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID=SecondaryCaptureImageStorage
    meta.MediaStorageSOPInstanceUID=generate_uid()
    ds=FileDataset(path,{},file_meta=meta,preamble=bytes(128))
    ds.SOPClassUID=meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID=meta.MediaStorageSOPInstanceUID
    ds.Rows,ds.Columns=2,4
    ds.PhotometricInterpretation=photo
    ds.SamplesPerPixel=1
    ds.BitsAllocated,ds.BitsStored,ds.HighBit,ds.PixelRepresentation=16,12,11,1
    ds.RescaleSlope,ds.RescaleIntercept=2,1
    ds.PixelPaddingValue,ds.PixelPaddingRangeLimit=-2048,-2047
    ds.WindowCenter=[1.5,0]
    ds.WindowWidth=[9,3]
    ds.VOILUTFunction="LINEAR"
    ds.PresentationLUTShape="INVERSE" if photo=="MONOCHROME1" else "IDENTITY"
    if malformed:
        ds.HighBit=12
    raw=np.asarray([[-2048,-2047,-2,-1],[0,1,2,2047]],dtype="<i2")
    ds.PixelData=raw.tobytes()
    ds.save_as(path,enforce_file_format=True)
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fails(action):
    try:
        action()
    except DicomAcquisitionError:
        return True
    return False

expected=np.asarray([[0,0,0,.25],[.5,.75,1,1]],dtype=float)
mask=np.asarray([[1,1,0,0],[0,0,0,0]],dtype=bool)
rows=[]
with tempfile.TemporaryDirectory() as temp:
    for photo in ("MONOCHROME1","MONOCHROME2"):
        path=Path(temp)/(photo+".dcm")
        checksum=build(path,photo)
        measured=read_native_dicom(path,checksum,window_index=0)
        reference=np.where(mask,0,1-expected) if photo=="MONOCHROME1" else expected
        assert np.array_equal(measured.pixels,reference)
        assert np.array_equal(measured.padding_mask,mask)
        assert fails(lambda:read_native_dicom(path,checksum))
        assert fails(lambda:read_native_dicom(path,"0"*64,window_index=0))
        rows.append(dict(status="PASS",geometry=measured.provenance))
    broken=Path(temp)/"broken.dcm"
    checksum=build(broken,"MONOCHROME2",True)
    assert fails(lambda:read_native_dicom(broken,checksum,window_index=0))
result=dict(status="PASS",scope="Generated native DICOM only",compared_display_pixels=16,
            independent_oracle="Explicit hand-computed signed 12-bit, nonunit rescale, asymmetric padding, linear threshold, and polarity",
            wrong_hash_rejected=True,ambiguous_window_rejected=True,malformed_high_bit_rejected=True,fixtures=rows)
Path(sys.argv[1]).write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(result))
