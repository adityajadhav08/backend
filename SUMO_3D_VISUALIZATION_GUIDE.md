# SUMO 3D Visualization & Real-World Simulation Guide

This guide explains how to upgrade your SUMO simulation from a flat 2D view to a realistic 3D environment using three different approaches.

---

## 1. SUMO Built-in 3D Mode (OpenGL)

SUMO-GUI has a built-in semi-3D mode that uses OpenGL rendering.

### ⚙️ How to Enable & Configure
1. **Enable OpenGL**: In the SUMO-GUI menu, go to `Settings` -> `GUISettings`.
2. **Camera Controls**:
   - **Rotate**: Hold `SHIFT` + `Left Mouse Button` and drag.
   - **Tilt**: Hold `ALT` + `Left Mouse Button` and drag.
   - **Zoom**: Use the scroll wheel.
3. **Visual Improvement Settings**:
   - Go to the `Visualization` tab in GUI Settings.
   - Set **"Show lane side vehicles"** to true.
   - Set **"Show junctions"** with textures if available.
   - Change **Background Color** to a dark grey or use a sky texture.

### 🏢 Loading Buildings (Polygons)
You can manually add buildings as polygons in an `.add.xml` file:
```xml
<additional>
    <!-- Simple 10m high building -->
    <poly id="office_1" type="building" color="gray" fill="1" layer="1" shape="10,10 20,10 20,20 10,20 10,10">
        <param key="height" value="10"/>
    </poly>
</additional>
```
Add this to your `.sumocfg`:
```xml
<input>
    <additional-files value="buildings.add.xml"/>
</input>
```

---

## 2. Real-World Map Import (OpenStreetMap)

This is the best way to get a realistic city layout with accurate buildings.

### 🌍 Step 1: Download OSM Data
1. Go to [OpenStreetMap.org](https://www.openstreetmap.org).
2. Use the **Export** button to select an area of a city.
3. Save the file as `map.osm`.

### 🛠️ Step 2: Convert to SUMO Network
Run this command to convert the map while keeping realistic road attributes:
```bash
netconvert --osm-files map.osm --output-file map.net.xml --geometry.remove --ramps.guess --junctions.join --tls.guess-signals --tls.discard-simple --remove-edges.isolated
```

### 🏙️ Step 3: Extract Buildings & Shapes
Use `polyconvert` to extract building footprints and green areas from the OSM file:
```bash
polyconvert --osm-files map.osm --net-file map.net.xml --type-file "C:\Program Files (x86)\Eclipse\Sumo\data\typemap\osmPolyconvert.typ.xml" --output-file map.poly.xml
```

### 🚀 Step 4: Final Configuration
Include the polygons in your `.sumocfg`:
```xml
<input>
    <net-file value="map.net.xml"/>
    <route-files value="map.rou.xml"/>
    <additional-files value="map.poly.xml"/>
</input>
```

---

## 3. SUMO → External 3D Engines

For "AAA" game-quality graphics (Unreal, Unity, Blender), SUMO acts as the "Traffic AI" while the engine handles the "Visuals."

### 🧊 Option A: Blender (High-End Renders)
Use the **Blender-osm** or **Sumo-Blender** scripts.
1. Export your SUMO net as Fbx/Obj.
2. In Blender, use a script to read `fcd-output` from SUMO.
3. Each object in Blender is mapped to a vehicle ID in SUMO.

### 🏎️ Option B: CARLA (The Industry Standard)
CARLA is built on Unreal Engine 4 and has built-in SUMO co-simulation.
- **Folder Structure**: `CARLA_Root/Co-Simulation/Sumo/`
- **Command**:
  ```bash
  python run_synchronization.py --sumo-cfg path/to/your/simulation.sumocfg
  ```
- **Script Snippet**: CARLA maps SUMO IDs to high-quality Blueprint actors (cars, pedestrians).

### 🎮 Option C: Unity 3D (TraCI Bridge)
You can use a C# TraCI client to bridge the two.

**Folder Structure:**
```
UnityProject/
├── Assets/
│   ├── Scripts/
│   │   ├── TraciClient.cs   (Communicates with SUMO)
│   │   └── VehicleManager.cs (Spawns Prefabs)
│   └── Prefabs/
│       └── Car_Model.prefab (Your 3D Model)
```

**Unity C# Concept:**
```csharp
void Update() {
    // 1. Get vehicle list from SUMO via TraCI
    var vehicles = traci.vehicle.getIDList();
    foreach (var id in vehicles) {
        // 2. Get position (X, Y)
        var pos = traci.vehicle.getPosition(id);
        // 3. Move the Unity 3D Prefab to that location
        GameObject.Find(id).transform.position = new Vector3(pos.x, 0, pos.y);
    }
}
```

---

## 💡 Recommendation
- Use **Option 2 (OSM)** for project reports and quick demos—it looks professional and realistic.
- Use **Option 3 (CARLA/Unity)** if you are building a simulation for a VR headset or a high-end presentation.
