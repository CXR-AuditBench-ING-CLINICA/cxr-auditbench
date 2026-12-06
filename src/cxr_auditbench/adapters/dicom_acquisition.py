"""Bounded DICOM acquisition preparation for native, single-frame grayscale data."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path

from .image_audit import MAX_IMAGE_BYTES, MAX_IMAGE_PIXELS


class DicomAcquisitionError(ValueError):
    """A sanitized acquisition-contract failure."""


@dataclass(frozen=True)
class DicomAcquisition:
    pixels: object
    padding_mask: object
    provenance: dict


def read_native_dicom(path: Path, expected_sha256: str, *, window_index: int | None = None) -> DicomAcquisition:
    """Return display-normalized FP64 pixels and a separate stored-domain mask.

    Scope is uncompressed explicit/implicit little endian, signed or unsigned
    8/16-bit allocation, single-channel, with validated LINEAR or LINEAR_EXACT
    windowing. This function does not itself admit an image to model inference.
    """
    try:
        import numpy as np
        from pydicom import dcmread
        from pydicom.multival import MultiValue
        from pydicom.pixels import pixel_array
        from pydicom.uid import ExplicitVRLittleEndian, ImplicitVRLittleEndian

        with Path(path).open("rb") as stream:
            data = stream.read(MAX_IMAGE_BYTES+1)
        encoded = sha256(data).hexdigest()
        if len(data)>MAX_IMAGE_BYTES or encoded != expected_sha256:
            raise DicomAcquisitionError("DICOM source bytes differ from the frozen digest or size limit.")
        ds=dcmread(BytesIO(data),force=False)
        syntax=str(ds.file_meta.TransferSyntaxUID)
        if syntax not in (ExplicitVRLittleEndian,ImplicitVRLittleEndian):
            raise DicomAcquisitionError("Transfer syntax has not been qualified.")
        size=(int(ds.Rows),int(ds.Columns))
        photos=str(ds.PhotometricInterpretation)
        allocated,stored,high,signed=(int(ds.BitsAllocated),int(ds.BitsStored),int(ds.HighBit),int(ds.PixelRepresentation))
        if (min(size)<1 or math.prod(size)>MAX_IMAGE_PIXELS or int(ds.SamplesPerPixel)!=1 or
                int(getattr(ds,"NumberOfFrames",1))!=1 or photos not in ("MONOCHROME1","MONOCHROME2") or
                allocated not in (8,16) or not 1<=stored<=allocated or high!=stored-1 or signed not in (0,1)):
            raise DicomAcquisitionError("DICOM geometry or pixel representation has not been qualified.")
        if hasattr(ds,"ModalityLUTSequence") or hasattr(ds,"VOILUTSequence") or hasattr(ds,"PresentationLUTSequence"):
            raise DicomAcquisitionError("Sequence-based transforms require a separate explicit contract.")
        raw=pixel_array(ds,raw=True)
        if raw.shape!=size or raw.dtype.kind not in "ui":
            raise DicomAcquisitionError("Decoded geometry or pixel type differs.")
        lo,hi=(-(2**(stored-1)),2**(stored-1)-1) if signed else (0,2**stored-1)
        if int(raw.min())<lo or int(raw.max())>hi:
            raise DicomAcquisitionError("Decoded values exceed the declared bit range.")
        padding=np.zeros(size,dtype=bool)
        if hasattr(ds,"PixelPaddingRangeLimit") and not hasattr(ds,"PixelPaddingValue"):
            raise DicomAcquisitionError("Padding range has no origin.")
        if hasattr(ds,"PixelPaddingValue"):
            pad_a=int(ds.PixelPaddingValue)
            pad_b=int(getattr(ds,"PixelPaddingRangeLimit",pad_a))
            if not lo<=pad_a<=hi or not lo<=pad_b<=hi:
                raise DicomAcquisitionError("Padding falls outside the signed stored range.")
            padding=(raw>=min(pad_a,pad_b)) & (raw<=max(pad_a,pad_b))
        if padding.all():
            raise DicomAcquisitionError("All source pixels are padding.")
        if hasattr(ds,"RescaleSlope") != hasattr(ds,"RescaleIntercept"):
            raise DicomAcquisitionError("A rescale requires both slope and intercept.")
        slope=float(getattr(ds,"RescaleSlope",1))
        intercept=float(getattr(ds,"RescaleIntercept",0))
        centers=ds.WindowCenter if isinstance(ds.WindowCenter,MultiValue) else [ds.WindowCenter]
        widths=ds.WindowWidth if isinstance(ds.WindowWidth,MultiValue) else [ds.WindowWidth]
        if len(centers)!=len(widths) or (len(centers)>1 and window_index is None):
            raise DicomAcquisitionError("Choose one prospective window when alternatives exist.")
        index=0 if window_index is None else window_index
        if type(index) is not int or not 0<=index<len(centers):
            raise DicomAcquisitionError("Window selection is outside the declared alternatives.")
        center,width=float(centers[index]),float(widths[index])
        function=str(getattr(ds,"VOILUTFunction","LINEAR"))
        if not all(map(math.isfinite,(slope,intercept,center,width))) or slope==0:
            raise DicomAcquisitionError("DICOM transform parameters must be finite and valid.")
        rescaled=raw.astype(np.float64)*slope+intercept
        if function=="LINEAR" and width>=1:
            normalized = ((rescaled > center-.5).astype(np.float64) if width == 1
                          else np.clip((rescaled-(center-.5))/(width-1)+.5,0,1))
        elif function=="LINEAR_EXACT" and width>0:
            normalized=np.clip((rescaled-center)/width+.5,0,1)
        else:
            raise DicomAcquisitionError("VOI function or width has not been qualified.")
        inverse=photos=="MONOCHROME1"
        expected_shape="INVERSE" if inverse else "IDENTITY"
        if str(getattr(ds,"PresentationLUTShape",expected_shape))!=expected_shape:
            raise DicomAcquisitionError("Presentation LUT and polarity contract differ.")
        result=1-normalized if inverse else normalized
        result[padding]=0
        if not np.isfinite(result).all():
            raise DicomAcquisitionError("Nonfinite DICOM display values.")
        return DicomAcquisition(result,padding,dict(
            source_sha256=encoded,stored_sha256=sha256(raw.astype("<i4").tobytes()).hexdigest(),
            display_sha256=sha256(result.astype("<f8").tobytes()).hexdigest(),
            padding_sha256=sha256(padding.tobytes()).hexdigest(),shape=list(size),allocated_bits=allocated,
            stored_bits=stored,pixel_representation=signed,transfer_syntax=syntax,photometric=photos,rescale=[slope,intercept],
            voi=[function,center,width,index],presentation_lut_shape=expected_shape))
    except DicomAcquisitionError:
        raise
    except (OSError, ValueError, TypeError, AttributeError, ImportError, OverflowError):
        raise DicomAcquisitionError("The declared DICOM acquisition could not be verified.") from None
