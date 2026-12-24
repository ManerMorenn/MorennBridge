# MorennBridge user guide

## 0. Installation

MorennBridge is a Blender *extension* (Blender 4.5 or newer).

1. Get `morennbridge-<version>.zip` from the releases page, or build it yourself from a checkout with
   `blender --command extension build --source-dir . --output-dir dist`.
2. Open *Edit → Preferences → Get Extensions*. Click the **⌄** button at the top right of the page and choose
   **Install from Disk…**, then pick the zip. No internet access is needed for this; if Blender asks about online
   access you can choose *Continue Offline*.
3. The extension is enabled right away and listed under *Installed*. It stays enabled across sessions once you save
   the preferences (Blender does this automatically unless auto-save is off).

![Get Extensions page with MorennBridge installed](images/10_preferences_extensions.png)

Developers can skip the zip and symlink the `morennbridge` folder into
`<Blender config>/extensions/user_default/morennbridge` instead (the test runner does exactly that).

To uninstall, open the same page, expand *MorennBridge* under *Installed* and use *Uninstall*.

## The sidebar tab

Everything lives in the **MorennBridge** tab of the 3D Viewport sidebar (press `N`). Panels, top to bottom:
Scene, Export, Import, Object, Armature, Pre-flight, Unreal Link, Log.

<img src="images/00_sidebar_overview.png" width="280" alt="The MorennBridge sidebar tab">

## 1. Set the scene up for Unreal

Unreal works in centimetres. Blender's default scene uses metres, which is what makes imported characters tiny,
armatures scaled by 100 and viewport clipping odd. The **Scene** panel shows the current state and offers two buttons.

<img src="images/01_scene_before_setup.png" width="280" alt="Scene panel on a metre scene">

- **Set Up Scene for Unreal** sets metric units with 1 unit = 1 cm, 30 fps, a frame range starting at 0, and the grid
  scale and clip range of every 3D viewport and camera. The clip ranges are Blender's own defaults in centimetres:
  1 cm to 1 km in the viewports, 10 cm to 1 km for cameras. A closer clip start makes the viewport's depth buffer
  coarser, and back faces then show through large meshes. It changes settings only, never your geometry.
- **Convert Scene to Unreal Units** is for a scene that was built in metres: every length is multiplied by 100
  (meshes, curves, metaballs, armatures, locations, location keyframes, length settings of modifiers and constraints,
  cameras, lights, the clip range of every 3D viewport) and then the units are switched, so everything keeps its
  physical size. What cannot be converted is reported: linked data, driver expressions, particle sizes, plain numbers
  in Geometry Nodes inputs.

Both report what they did in the **Log** panel.

<img src="images/02_scene_after_setup.png" width="280" alt="Scene panel after setup, with the log">

All values (clip range, fps, grid) are preferences: *Edit → Preferences → Add-ons → MorennBridge*.

## 2. Export static meshes

Select the objects and press **Export Selected** (or **Static** to force the type). Each selected mesh becomes one
`SM_<Name>.fbx` in the export folder, with its satellites. Curves, surfaces, text and metaballs export as meshes too.
A collection instance exports as one mesh named after the instancer, and Geometry Nodes instances become real
geometry.

| You create | MorennBridge exports |
|---|---|
| child mesh named `UCX_<Name>` / `UBX_` / `USP_` / `UCP_` (or role *Collision*) | `UCX_SM_<Name>_01` … simple collision |
| child empty named `SOCKET_<name>` (or role *Socket*) | `SOCKET_<name>`, an Unreal socket |
| meshes `<Name>_LOD1`, `<Name>_LOD2` … (or role *LOD* with an index) | LOD chain (`LOD1_SM_<Name>` …) |
| **Generate collision mesh** checked | `SM_<Name>_COLL`, a decimated copy for Unreal's *Complex Collision Mesh* slot |

![Export panel with a crate, its collision box, a socket and a LOD](images/03_export_static_setup.png)

Settings in the panel: the export **folder**, the Unreal content **path** written into the manifest, **Files**
(one FBX per asset, or one combined file whose nodes become separately named assets), and the **triangle ratio** of
the generated collision mesh (0.1 keeps 10 % of the triangles; tiny meshes fall back to an undecimated copy).

A combined file is named after its main asset: the active object, the one *Join* (Ctrl+J) would merge the others
into, so several combined exports from one .blend file do not overwrite each other. Click the main mesh last before
exporting; its *UE path* applies to the whole file. Without an active mesh among the exported ones, the export stops
(E026). Set **Name**, under *Files* (*Combined file name* in the preferences), to *Blend file* to name the file after
the .blend file instead.

What happens on export, so you do not have to think about it:

- names are normalised (`Crate.001` → `SM_Crate`, an existing `SM_` prefix is not doubled; set *Name* in the
  Object panel to override), ASCII punctuation is replaced, accents and non-Latin letters are kept;
- hidden objects are skipped and listed in the Log, including objects in excluded collections; collision, LOD and
  socket objects still go with their mesh when they are hidden;
- the mesh is evaluated with its modifiers, triangulated, written at the origin with rotation and scale applied,
  with smoothing groups, custom normals, tangents, UVs and vertex colours;
- the file is in Unreal's axis system and in centimetres, so Unreal rotates and scales nothing; a Blender object
  facing −Y (visible in *Front* view) faces +Y in Unreal, the same orientation as Epic's mannequins;
- a `<batch>.morenn.json` manifest next to the files records what was written and how Unreal should import it.

The **Log** panel lists each file and says when an existing file was replaced; **Open** shows the folder of the
selected line. The **Object** panel holds per-object overrides: *Export* to leave an object out, export name, Unreal
destination path, role, LOD index and parent, collision type, and buttons that create convention objects (socket,
box/convex/sphere/capsule collision, LOD chain) for the active mesh.

<img src="images/04_export_done_log.png" width="280" alt="Log after an export">

## 3. Export skeletal meshes and animations

Select the armature (or any mesh skinned to it) and press **Export Selected** or **Skeletal**. The armature and all
meshes skinned to it become one `SKM_<Name>.fbx`. Rules that make Unreal happy are enforced for you:

- a single root bone (the pre-flight check offers to add one); root motion belongs on the root bone, because Unreal
  ignores motion of the armature object: animation exports stop with `E002` when something moves it;
- exported bones are the deform bones, bones tagged *Always export* (Armature panel), `ik_*` and `SOCKET_*` bones,
  and their ancestors; weights on other bones are merged into the nearest exported ancestor; at most eight
  influences per vertex (preference);
- shape keys survive modifiers, morph targets are exported;
- LOD meshes skinned to the same armature (`Body_LOD1`, `Body_LOD2` …, or role *LOD* with an index) become the
  skeletal mesh's LODs, written as an FBX LOD group that both Unreal importers read; a LOD may be made of several
  meshes;
- bones are written with the X axis along the bone (Unreal/Maya convention) for Blender-made rigs; rigs imported
  from Unreal keep their original convention bone by bone, so re-exports match the Unreal skeleton exactly;
- the temporary `Armature` node Blender normally adds above the root bone is removed from the file, so the root
  bone is the real root in Unreal and no extra bone appears.

**Export Animations** writes one FBX per animation, named `A_<Rig>_<Action>`. The **Source** dropdown chooses the
active action, the actions of the rig (assigned to it, or unassigned and using only its bones), each NLA strip, or
the scene frame range. The pose is baked visually, so
constraints, drivers and NLA blending are included, every frame gets a key, and the file carries only the skeleton
(the mesh is optional, preference *Include mesh in animation files*). In Unreal, import these onto the Skeleton
created by the matching `SKM_` import.

## 4. Pre-flight validation

**Validate Selection** (also run automatically by every export) lists problems with a code, a severity and, when
possible, a one-click fix. Errors block the export; warnings do not. **Export Anyway** appears when there are errors
and repeats the last export regardless. [Issue codes](ISSUES.md) explains each code.

<img src="images/05_preflight_issues.png" width="280" alt="Pre-flight panel listing issues with fix buttons">

Typical items: `E001` several root bones (fix: add `root`), `E003` mirrored scale (fix: apply), `E010` bone names
Unreal would rewrite such as `spine.001` (fix: rename them the way Unreal would, so names match on both sides),
`E004` prop parented to a bone without skinning (fix: rigid bind), `W005` missing UV map, `W007` empty material slot
(fix: assign `M_Default`), `W016` scene not in centimetres (fix: set up scene), `I009` too many bone influences.
*Fix All* applies every available fix and carries on when one fails; *Select Offenders* selects the objects involved.

## 5. Import from Unreal

**Import → Import from Unreal (FBX)** accepts one or several files exported by Unreal (static meshes, skeletal
meshes, animations), binary or ASCII. Compared with Blender's stock importer:

![Left: MorennBridge import. Right: Blender's stock importer, same file.](images/06_import_compare.png)

- the `root` bone is a real bone again (the stock importer turns Unreal's root node into the armature object);
- every bone is re-oriented so that it points to its child, bone by bone: Unreal skeletons are not uniform (UE4 and
  ALS mannequins use the opposite axis on the right arm and the left leg, the root points up, feet point forward);
  the change is exact, so animations and re-exports stay correct;
- bones get sensible lengths (toward the farthest aligned child; twist and IK helpers short), collections
  *Deform / IK / Helpers*, and the per-bone axis is stored and shown in the Armature panel;
- the armature is named after the asset, meshes `<Asset>_Mesh`, `UCX_` meshes become wire collision objects
  parented to their mesh, Unreal LOD groups become LOD chains, the action is renamed after the file;
- Blender keeps 63 bytes of a name, and some morph targets have longer names (MetaHuman faces have some): their
  shape keys get Blender's shortened names, and the export writes the full names again;
- data arrives in centimetres; a metre scene is rescaled automatically (the panel suggests running the scene setup
  first).

<img src="images/07_armature_panel.png" width="280" alt="Armature panel showing the per-bone Unreal axis">

Options on the import dialog: *Convert bone axes*, *Tidy hierarchy*, *Reset pose*. The Armature panel lets you
flip the convention of a whole rig later (**Convert Bone Axes**) and override the axis of a single bone.

## 6. Unreal Link (push and pull)

<img src="images/08_unreal_link.png" width="280" alt="Unreal Link panel while Allow Online Access is off">
<img src="images/15_unreal_link_found.png" width="280" alt="Unreal Link panel after Find Unreal found an editor">

With two plugins enabled in the Unreal project (*Python Editor Script Plugin* and *Editor Scripting Utilities*) and
*Enable Remote Execution?* on in its project settings (see [Unreal setup](UE_SETUP.md)), **Find Unreal** lists the
running editors. **Push Last Export to Unreal** imports the last manifest with the correct
Interchange (or legacy) settings, renames the skeleton and physics asset with your prefixes, links the generated
collision mesh as Complex Collision Mesh and saves. **Pull Selected Assets from Unreal** exports the assets selected
in Unreal's Content Browser and imports them here. Blender's *Allow Online Access* preference must be on.

FBX has no place for the settings of an Unreal animation asset (root motion, root lock, retarget source, rate
scale, looping, additive settings). Pull stores them on the Blender action, and pushing that action sets them on
the new asset again. Material slots work the same way: Unreal's FBX names materials after the material assets,
so Pull records each slot and its material, and a push restores both, also when it replaces the original asset.

*Push to Unreal after export* needs an editor in the list, so press **Find Unreal** first; otherwise the Log says the
push was skipped. Blender stays usable while Unreal imports: the panel shows the status, and the Log gets the
result when Unreal answers. Push and Pull are greyed out until then.

Push and Pull were verified with Unreal Engine 5.8.4. Property names on the Unreal side that do not exist in a given
engine version are skipped and logged.

## 7. Preferences

*Edit → Preferences → Add-ons → MorennBridge* (expand the entry). Everything the buttons do is driven by these
settings; the defaults are what the rest of this guide describes.

![MorennBridge add-on preferences](images/09_preferences_addon.png)

| Group | Settings |
|---|---|
| **Naming** | Prefixes for static meshes (`SM_`), skeletal meshes (`SKM_`), skeleton (`SKEL_`) and physics asset (`PHYS_`, both applied by the Unreal-side script), animations (`A_`); the list of known prefixes that are stripped before re-prefixing; the animation name template `{prefix}{rig}_{action}`; the generated collision mesh name `{asset}_COLL`. |
| **Export** | Bone axis convention for Blender-made rigs (primary = Unreal axis along the bone, default X; secondary default Y); max bone influences per vertex (8); vertex colour space (sRGB); smoothing (smoothing groups); triangulate; export tangents; static mesh files (one per asset or combined) and the combined file's name (main asset or .blend file); LOD mode (Auto = `LOD<i>_Name` pattern for Interchange, FBX LOD group nodes for the legacy importer; skeletal mesh LODs are always an FBX LOD group); strip the armature null node (keep on); include the mesh in animation files; textures (names only or copy next to the FBX); generated collision mesh file (same file or separate) and its minimum face count. |
| **Unreal import** | Which Unreal importer the files target (Interchange, the UE 5.8 default, or legacy); default UE content path; Nanite; lightmap UV generation; physics asset creation; materials and textures; renaming of skeleton/physics asset; saving; animation frame alignment; linking the generated collision mesh as Complex Collision Mesh; letting Unreal recompute tangents. These feed the manifest and the push script. |
| **Import from Unreal** | Convert bone axes; per-bone axis detection tolerance (45°); bone alignment tolerance for lengths (15°); root, helper and minimum bone lengths (cm); reset pose after mesh import; connect bones when heads touch tails; tidy the hierarchy; animation frame offset. |
| **Scene setup** | Viewport clip start and end (1 cm, 1 km; the end also applies to cameras), grid scale, frame rate, start frame at 0, camera clip ranges and the camera clip start (10 cm). |
| **Unreal remote execution** | Multicast group and port (`239.0.0.1:6766`), bind address (`0.0.0.0` works on macOS), command IP (this machine, `127.0.0.1`), discovery and command timeouts. Must match the Unreal project's Python settings ([Unreal setup](UE_SETUP.md)). |

Per-object and per-armature overrides live in the **Object** and **Armature** panels, not in the preferences.

## 8. Checking the result in Unreal

Until the push feature is confirmed, import manually with the settings listed in
[Conventions](CONVENTIONS.md#manual-unreal-import-settings), then check:

1. a combined file gives one asset per node with the right names, `SM_x` and `SM_x_COLL` from one file;
2. LOD chains and collision pieces bind to the right mesh;
3. skeletal meshes have a single root bone, no `Armature` bone, bones at scale 1, the reference pose equal to the
   Blender rest pose; a re-exported Unreal character round-trips;
4. animations have the right length at 30 and 24 fps and play on the original Unreal skeleton;
5. morph targets, vertex colours (sRGB by default) and the complex collision mesh behave as expected.
