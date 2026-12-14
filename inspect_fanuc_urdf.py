#!/usr/bin/env python3
import os
import subprocess
import xml.etree.ElementTree as ET

xml = subprocess.check_output(["rosparam", "get", "/robot_description"], text=True)
# rosparam emits the value as a YAML-quoted string; ask Python YAML to decode it.
import yaml
xml = yaml.safe_load(xml)
root = ET.fromstring(xml)
print("ROBOT", root.attrib.get("name"))
for link in root.findall("link"):
    visuals = link.findall("visual")
    print("LINK", link.attrib.get("name"), "visuals", len(visuals), "collisions", len(link.findall("collision")))
    for visual in visuals:
        mesh = visual.find("geometry/mesh")
        if mesh is None:
            print("  GEOMETRY_NON_MESH")
            continue
        uri = mesh.attrib.get("filename", "")
        scale = mesh.attrib.get("scale", "(none)")
        resolved = uri
        exists = False
        if uri.startswith("package://"):
            pkg, rel = uri[len("package://"):].split("/", 1)
            pkg_path = subprocess.check_output(["rospack", "find", pkg], text=True).strip()
            resolved = os.path.join(pkg_path, rel)
            exists = os.path.isfile(resolved)
        print("  MESH", uri, "scale", scale, "exists", exists, "path", resolved)
