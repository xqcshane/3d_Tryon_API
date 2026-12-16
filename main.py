import struct
from threading import Lock
from fastapi import FastAPI, UploadFile, HTTPException, Response
from numpy.linalg import LinAlgError
from algorithms.rig import transfer

app = FastAPI(title="EasyWear GLB Rigging")
lock = Lock()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/rig", response_class=Response, responses={200: {"content": {"model/gltf-binary": {}}}})
def rig(avatar: UploadFile, garment: UploadFile):
    if any(f.size is None or f.size > 128 * 1024**2 for f in (avatar, garment)):
        raise HTTPException(413, "Maximum 128 MiB per GLB")
    with lock:
        try:
            result = transfer(avatar.file.read(), garment.file.read())
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, struct.error,
                OverflowError, RecursionError, LinAlgError, BufferError) as exc:
            raise HTTPException(422, "Invalid or unsupported GLB. Check body skin and static garment.") from exc
    return Response(result, media_type="model/gltf-binary",
                    headers={"Content-Disposition": 'attachment; filename="rigged.glb"'})
