# Changelog

## 0.1.2 (2026-12-17)

- A combined file is named after its main asset, the active object (the one *Join* would merge the others into),
  instead of the .blend file, so several combined exports from one .blend file no longer overwrite each other. The
  main asset also gives the file its Unreal folder. Without an active mesh among the exported ones, the export stops
  with E026. The new *Combined file name* preference, also under *Files* in the Export panel, names the file after
  the .blend file again.
- Import works with Blender 5.4, in development: its FBX importer now applies the scene's unit scale, which made
  imports into centimetre scenes 100 times too large, and turns bones towards their children by default, which
  changed the bone axes the conversion to Unreal's convention starts from. MorennBridge imports with the unit scale
  at 1 and that option off.

## 0.1.1 (2026-11-28)

- Scene setup: 3D viewports get Blender's default clip range in centimetres, 1 cm to 1 km (was 0.1 cm to 10 km),
  and cameras start at 10 cm, a new *Camera clip start* preference. The closer clip start made the viewport's depth
  buffer ten times coarser than in a default Blender scene, so back faces showed through large meshes.
- Convert Scene scales the clip range of every 3D viewport by the same factor as the scene, as it already did for
  cameras, instead of resetting viewports and cameras to the preference values afterwards.
- Skeletal mesh export: the bind matrices (pose nodes, skin cluster `TransformLink` and `Transform`) are recomputed
  in double precision from the bones' node transforms, so the two agree as in Unreal's own exports. Blender writes
  them from the same float32 rest pose through different products, so they drifted apart down a bone chain (a
  mannequin finger: 1.5e-4) past the tolerance Unreal validates the bind pose with, and every such import logged
  "invalid bind pose ... rebind using the time zero pose" and rebound from the node transforms instead.

## 0.1.0 (2026-11-05)

First public version. Requires Blender 4.5 or newer.

- Scene setup for Unreal units (1 unit = 1 cm) and conversion of existing metre scenes, including constraint and
  metaball lengths.
- Static mesh, skeletal mesh and animation export with Unreal's axis convention, centimetres, smoothing groups,
  tangents, collision/socket/LOD naming, skeletal mesh LODs, generated collision meshes and a JSON manifest.
- Shape keys export with their vertex groups applied. Muted shape keys are exported too, as Blender's own exporter
  does; shape keys that move nothing are left out of skeletal mesh files.
- Skin clusters are written only for the bones that weight a mesh, so Unreal imports skeletal meshes with many bones
  and LODs much faster.
- Curves, surfaces, text, metaballs, Geometry Nodes instances and collection instances export as meshes.
- Import of Unreal FBX exports, binary or ASCII: root bone restored, per-bone axis conversion, bone lengths,
  hierarchy clean-up. Morph target names longer than Blender allows come back in full on export.
- Pre-flight validation with automatic fixes, documented issue codes and an Export Anyway button.
- Unreal Link: Python remote execution client and editor-side import/export scripts, verified with Unreal Engine
  5.8.4. Unreal-only animation settings (root motion, retarget source…) and material slots survive a pull and push.
