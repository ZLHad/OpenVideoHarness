import base64, json, sys
sys.path.insert(0, "tools")
from model3d import fixture, glb
t = sys.argv[1]
g, blob = fixture.build()
g["extensionsUsed"] = g["extensionsRequired"] = ["KHR_draco_mesh_compression"]
g["animations"][1]["name"] = "bend"
glb.write_glb(f"{t}/draco.glb", g, blob)
g, blob = fixture.build()
g["buffers"] = [{"byteLength": len(blob), "uri": "data:application/octet-stream;base64," + base64.b64encode(blob).decode()}]
g["images"] = [{"uri": "textures/checker.png"}]
open(f"{t}/lost.gltf", "w").write(json.dumps(g))
open(f"{t}/not.glb", "w").write("hello")
