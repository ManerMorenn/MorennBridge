# MorennBridge conventions

See the [user guide](USER_GUIDE.md) for the panel-by-panel walkthrough.

## Units and axes
- Blender scene: **1 unit = 1 cm** (Scene panel → *Set Up Scene for Unreal*). Metre scenes still export correctly (data is rescaled while staging) but importing UE files into a metre scene needs a rescale, so work in centimetres.
- Exported files are written in Unreal's own axis convention (Z-up, front −Y, right-handed, centimetres). Unreal does not rotate or rescale anything on import. A model facing −Y in Blender (visible in *Front* view) faces +Y in Unreal, the same orientation as Epic's `SKM_Manny`.
- Every exported file carries `MorennBridge|BoneAxes` in its FBX global settings so the importer knows which bone convention was used.
- Vertex colours are written in sRGB (*Vertex colors* preference). Both Unreal importers store the same 8-bit values Blender shows: exactly for byte colour attributes, within one step for float ones (Unreal truncates).
- On a mesh with shape keys whose vertices each have a single normal, normals are written per vertex, as in Unreal's own exports: Unreal reads per-corner normals of such meshes slowly. Split normals stay per face corner.

## Names
| Thing | Blender | FBX node / UE asset |
|---|---|---|
| Static mesh | `Crate`, `SM_Crate`, `Crate.001` | `SM_Crate` |
| Skeletal mesh (armature + skinned meshes) | armature `Hero` | `SKM_Hero` (skeleton `SKM_Hero_Skeleton`, renamed to `SKEL_Hero` by the UE script) |
| Simple collision | child mesh `UCX_Crate` / `UBX_…` / `USP_…` / `UCP_…` (or role = Collision) | `UCX_SM_Crate_01` |
| Generated collision mesh | *Generate collision mesh* checkbox | `SM_Crate_COLL` (separate asset; assign it as **Complex Collision Mesh** on `SM_Crate`) |
| Socket | child empty `SOCKET_Lid` | `SOCKET_Lid` (child of the mesh node) |
| LOD | `Crate_LOD1`, `Crate_LOD2` (or role = LOD + index) | Interchange: `LOD0_SM_Crate`, `LOD1_SM_Crate`; legacy: LodGroup `SM_Crate` with `SM_Crate_LOD0`… |
| Skeletal mesh LOD | `Body_LOD1` … skinned to the same armature (or role = LOD + index) | LodGroup `SKM_Hero_LodGroup` with `SKM_Hero_LOD0`, `SKM_Hero_LOD1`… for both importers; a level with several meshes is a node holding them |
| Animation | action `Run` on armature `Hero` | `A_Hero_Run` |
| Combined file (*Files*: *Combined file*) | static meshes `Crate` (active object) and `Barrel` | file `SM_Crate.fbx` (`<blend>.fbx` with *Combined file name* = *Blend file*) with nodes `SM_Crate` and `SM_Barrel`, one asset each |

Prefixes are stripped before being re-applied (`SM_Crate` does not become `SM_SM_Crate`); `.001` suffixes are removed; ASCII punctuation (`.`, space, `/`, …) is replaced, accents and non-Latin letters are kept. Use *Export name* on the object to override the base name.

Collision pieces are named after the asset, also when it has LODs (`UCX_SM_Crate_01`): Interchange binds them to the mesh or to its LOD group. The legacy importer binds them to the LOD0 node, so with LODs and *UE importer = Legacy* they are named `UCX_SM_Crate_LOD0_01`. Interchange ignores everything inside an FBX LOD group, sockets included: keep the `LOD<i>_Name` LOD mode (the default for Interchange) for meshes with sockets.

A curve, surface, text or metaball exports like a static mesh. A collection instance exports as one static mesh named after the instancer, joining the meshes of the collection.

Hidden objects are skipped, including objects in excluded collections. Collision, LOD and socket objects follow their mesh even when hidden.

Bone names must survive Unreal's sanitising (`spine.001` would become `spine_001`; both importers drop an FBX namespace, so Mixamo's `mixamorig:Hips` becomes `Hips`): the pre-flight check offers a one-click rename so Blender and Unreal use identical names.

## Skeletons
- One root bone (`root` by convention). Root motion lives on the root bone: Unreal ignores motion of the armature *object* and of its parents.
- Bones exported: deform bones, bones tagged *Always export*, `ik_*` and `SOCKET_*` bones, plus their ancestors. Weights on other bones are merged into the nearest exported ancestor. At most *Max bone influences* (default 8) per vertex.
- A mesh gets a skin cluster only for the bones that weight some of its vertices; the other bones stay in the skeleton, with their rest pose in the bind pose. Unreal checks the bind pose once per cluster, so a cluster for every bone on every LOD made a MetaHuman face take minutes to import. The bind matrices (pose nodes, cluster `TransformLink` and `Transform`) are recomputed in double precision from the bones' node transforms: Blender writes both from the same float32 rest pose through different products, so they drift apart down a bone chain past the 1e-4 tolerance Unreal validates the bind pose with, and a failed check makes Unreal rebind every bone from the time-zero pose instead ("invalid bind pose" in the import log).
- Shape keys that move no vertex are left out of skeletal mesh files unless they are animated: Unreal drops such morph targets anyway, and Unreal's own exports carry one per morph target on every LOD after the first.
- Blender-made rigs are exported with the X axis along the bone (Unreal/Maya convention). Rigs imported from Unreal keep their original convention (stored on the armature).
- The temporary `Armature` null node is removed from the file, so the root bone is the FBX root (works for both Unreal importers and other engines).

## Manual Unreal import settings
**Interchange (UE 5.8 default)**, in the import dialog:

- Common Meshes: *Recompute Normals* **off**, *Recompute Tangents* on (MikkTSpace), *Bake Meshes* on, *Import LODs* on, *Import Sockets* on, Vertex Color *Replace*.
- Static Meshes: *Combine Static Meshes* **Do Not Combine** (a combined MorennBridge file then yields one asset per node), *Import Collision According To Mesh Name* on, *One Convex Hull Per UCX* on, Nanite/lightmap UVs as you prefer.
- Skeletal Meshes: *Import Morph Targets* on, *Use T0 As Ref Pose* off, *Create Physics Asset* as you prefer, *Bone Influence Limit* 0 (engine max) or 8.
- Animations: *Animation Range* Timeline, *Import Bone Tracks* on; pick the Skeleton created by the mesh import.
- Materials: Interchange turns every FBX material into a material instance, whatever *New Material Asset Type* says (that setting is for other formats). An existing material of the same name in the destination folder is reused.
- *Translator Settings* (three-dot button at the end of the dialog's *Import Source* line, saved per user): *Force Front XAxis* **off**.

**Legacy FBX importer** (set `Interchange.FeatureFlags.Import.FBX=0`): Normal Import Method *Import Normals* (and Tangents), *Import Mesh LODs* on, *Convert Scene Unit* on, *Force Front XAxis* off, *Auto Generate Collision* off when UCX pieces are provided. Several meshes in one file are named `<File>_<Node>` by this importer; use one file per asset.

## Manifest
Every export writes `<batch>.morenn.json` next to the FBX files. The Unreal-side script consumes it, and your own tools can too. `<batch>` is the name of the .blend file.

Top level:

| Key | Content |
|---|---|
| `version` | Format version, currently 1. Raised on any change that breaks readers |
| `generator`, `blender`, `created` | Add-on version, Blender version, ISO 8601 time |
| `ue_importer` | `INTERCHANGE` or `LEGACY` |
| `options` | Import options from the preferences: Nanite, lightmap UVs, physics asset, materials, textures, influence limit, frame alignment, tangents, saving, skeleton and physics prefixes, complex collision link |
| `items` | One entry per FBX file |

Each item:

| Key | Content |
|---|---|
| `file`, `path` | File name and absolute path |
| `kind` | `STATIC_MESH`, `SKELETAL_MESH` or `ANIMATION` |
| `destination_path` | Unreal folder for the assets |
| `single_asset` | True when the file yields one asset, named after the file |
| `assets` | The assets inside the file, see below |
| `lod_mode` | `LOD_NAMING` or `LODGROUP_NODES` (static meshes; skeletal LODs are always a LodGroup) |
| `bone_axes`, `bone_axes_map` | Bone convention and per-bone exceptions (skeletal and animation files) |
| `skeleton`, `root_bone`, `morph_targets`, `source_armature` | Skeletal and animation files |
| `fps`, `frame_start`, `frame_end`, `stack` | Animation files |
| `ue_settings` | Animation files of an action pulled from Unreal: the asset settings FBX cannot hold, as Pull recorded them (property name to value, enums by name, assets by path). Set on the new asset after the import |

Each asset has `node` (the FBX node) and `name` (the Unreal asset). Static meshes add `lods`, `collisions`, `sockets`, and `collision_mesh` with `collision_ratio` when a collision mesh was generated. Generated collision meshes have `role` set to `COLLISION_MESH`. Skeletal meshes add `meshes` (in LOD0), `lods` and `bones`. A mesh pulled from Unreal adds `ue_materials`, slot name to material asset path as Pull recorded them: the FBX materials are named after these slots, and the push gives each slot its material again.
