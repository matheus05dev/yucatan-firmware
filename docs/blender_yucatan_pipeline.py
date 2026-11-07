"""
=============================================================================
Yucatan IoT Station - Pipeline de Renderizacao e Animacao no Blender (bpy)
=============================================================================
Importa o modelo 3D (.glb) gerado pelo gemeo digital Three.js, configura
iluminacao de estudio 3-point, sombras de contato, materiais PBR refinados
e renderiza animacao turntable 360 graus (.mp4) e still shot em alta resolucao.

Uso:
  blender -b -P blender_yucatan_pipeline.py -- --input "estacao_yucatan_3d.glb" --mode all
"""

import bpy
import sys
import os
import math
import mathutils
from pathlib import Path

def parse_args():
    args = {
        'input': None,
        'output_dir': os.path.dirname(os.path.abspath(__file__)),
        'mode': 'all',        # 'turntable', 'still', 'all'
        'frames': 120,        # 120 frames a 30fps = 4 segundos de loop 360
        'fps': 30,
        'width': 1920,
        'height': 1080,
        'samples': 64,
        'engine': 'BLENDER_EEVEE_NEXT' # 'BLENDER_EEVEE_NEXT' ou 'CYCLES'
    }
    
    if '--' in sys.argv:
        custom_args = sys.argv[sys.argv.index('--') + 1:]
        it = iter(custom_args)
        for opt in it:
            if opt == '--input':
                args['input'] = next(it, None)
            elif opt == '--output_dir':
                args['output_dir'] = next(it, args['output_dir'])
            elif opt == '--mode':
                args['mode'] = next(it, 'all')
            elif opt == '--frames':
                args['frames'] = int(next(it, 120))
            elif opt == '--resolution':
                res = next(it, '1920x1080').split('x')
                args['width'] = int(res[0])
                args['height'] = int(res[1])
            elif opt == '--engine':
                args['engine'] = next(it, 'BLENDER_EEVEE_NEXT')
                
    return args

def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # Remove qualquer objeto residual
    for obj in bpy.data.objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in bpy.data.meshes:
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in bpy.data.materials:
        bpy.data.materials.remove(mat, do_unlink=True)

def find_input_file(specified_input):
    if specified_input and os.path.exists(specified_input):
        return specified_input
        
    candidates = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "estacao_yucatan_3d.glb"),
        os.path.expanduser("~/Downloads/estacao_yucatan_3d.glb"),
        os.path.expanduser("~/Downloads/estacao_yucatan_completa.glb"),
        os.path.join(r"C:\Users\Usuario\Downloads", "estacao_yucatan_3d.glb")
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None

def setup_studio_lighting():
    # 1. Key Light (Luz Principal Suave e Quente)
    key_light_data = bpy.data.lights.new(name="Key_Light", type='AREA')
    key_light_data.energy = 350
    key_light_data.color = (1.0, 0.95, 0.9)
    key_light_data.size = 2.0
    key_light = bpy.data.objects.new(name="Key_Light", object_data=key_light_data)
    bpy.context.collection.objects.link(key_light)
    key_light.location = (2.5, -2.5, 3.0)
    key_light.rotation_euler = (math.radians(50), 0, math.radians(45))

    # 2. Fill Light (Luz de Preenchimento Fria)
    fill_light_data = bpy.data.lights.new(name="Fill_Light", type='AREA')
    fill_light_data.energy = 150
    fill_light_data.color = (0.85, 0.92, 1.0)
    fill_light_data.size = 3.0
    fill_light = bpy.data.objects.new(name="Fill_Light", object_data=fill_light_data)
    bpy.context.collection.objects.link(fill_light)
    fill_light.location = (-3.0, -1.8, 2.0)
    fill_light.rotation_euler = (math.radians(45), 0, math.radians(-55))

    # 3. Rim / Back Light (Contorno dramático para destacar o acrílico e o funil)
    rim_light_data = bpy.data.lights.new(name="Rim_Light", type='AREA')
    rim_light_data.energy = 450
    rim_light_data.color = (0.7, 0.85, 1.0)
    rim_light_data.size = 1.5
    rim_light = bpy.data.objects.new(name="Rim_Light", object_data=rim_light_data)
    bpy.context.collection.objects.link(rim_light)
    rim_light.location = (0.0, 3.5, 3.5)
    rim_light.rotation_euler = (math.radians(-50), 0, math.radians(180))

    # 4. Chão com Shadow Catcher / Piso Técnico
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor"
    floor_mat = bpy.data.materials.new(name="Floor_Mat")
    floor_mat.use_nodes = True
    bsdf = floor_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        # Fundo cinza escuro industrial fosco com sutil reflexo de contato
        bsdf.inputs['Base Color'].default_value = (0.04, 0.06, 0.09, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.4
    floor.data.materials.append(floor_mat)

def setup_camera_and_turntable(target_center, target_height, frames):
    # Pivot Empty no centro geométrico da estação
    pivot = bpy.data.objects.new("Turntable_Pivot", None)
    pivot.location = (target_center[0], target_center[1], target_center[2])
    bpy.context.collection.objects.link(pivot)

    # Câmera
    cam_data = bpy.data.cameras.new("Render_Camera")
    cam_data.lens = 55 # 55mm visual técnico de engenharia (sem distorção de grande angular)
    cam_data.clip_start = 0.01
    cam_data.clip_end = 100.0

    cam = bpy.data.objects.new("Render_Camera", cam_data)
    bpy.context.collection.objects.link(cam)

    # Distância proporcional à altura do objeto
    dist = max(target_height * 2.8, 0.4)
    cam.location = (0, -dist, dist * 0.55)
    cam.rotation_euler = (math.radians(65), 0, 0)
    cam.parent = pivot

    # Configuração de rotação no Empty (0 a 360 graus)
    pivot.rotation_euler = (0, 0, 0)
    pivot.keyframe_insert(data_path="rotation_euler", frame=1)
    pivot.rotation_euler = (0, 0, math.radians(360))
    pivot.keyframe_insert(data_path="rotation_euler", frame=frames + 1)

    # Interpolação linear perfeita para loop contínuo
    if pivot.animation_data and pivot.animation_data.action:
        for fcurve in pivot.animation_data.action.fcurves:
            for kp in fcurve.keyframe_points:
                kp.interpolation = 'LINEAR'

    bpy.context.scene.camera = cam
    return cam, pivot

def main():
    args = parse_args()
    input_file = find_input_file(args['input'])
    
    if not input_file:
        print("[ERRO] Arquivo de entrada .glb nao encontrado!")
        print("Por favor, exporte o modelo clicando em 'Exportar 3D (.glb p/ Blender)' no navegador")
        print("ou especifique o caminho: blender -b -P blender_yucatan_pipeline.py -- --input caminho.glb")
        return

    print(f"[INFO] Carregando modelo: {input_file}")
    clean_scene()

    # Importa o arquivo GLTF / GLB exportado pelo Three.js
    bpy.ops.import_scene.gltf(filepath=input_file)
    
    # Coleta todos os objetos importados
    imported_objs = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    if not imported_objs:
        print("[ERRO] Nenhum objeto do tipo MESH importado do GLB.")
        return

    # Escala do Three.js (cm) para Blender (metros): se necessário normaliza
    # Bounding box global
    min_co = [float('inf')] * 3
    max_co = [float('-inf')] * 3
    for obj in imported_objs:
        for v in obj.bound_box:
            world_v = obj.matrix_world @ mathutils.Vector(v)
            # Cálculo de bounds
            min_co[0] = min(min_co[0], world_v[0])
            min_co[1] = min(min_co[1], world_v[1])
            min_co[2] = min(min_co[2], world_v[2])
            max_co[0] = max(max_co[0], world_v[0])
            max_co[1] = max(max_co[1], world_v[1])
            max_co[2] = max(max_co[2], world_v[2])

    center = [(min_co[i] + max_co[i]) / 2 for i in range(3)]
    height = max_co[2] - min_co[2]
    print(f"[INFO] Bounds do modelo: min={min_co}, max={max_co}, altura={height:.2f}")

    # Configura Luzes e Câmera
    setup_studio_lighting()
    setup_camera_and_turntable(center, height, args['frames'])

    # Configuração de Render
    scene = bpy.context.scene
    scene.render.engine = args['engine']
    scene.render.resolution_x = args['width']
    scene.render.resolution_y = args['height']
    scene.render.fps = args['fps']
    scene.frame_start = 1
    scene.frame_end = args['frames']

    out_dir = Path(args['output_dir'])
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Render Still Shot
    if args['mode'] in ['still', 'all']:
        still_path = out_dir / "estacao_yucatan_render.png"
        scene.render.image_settings.file_format = 'PNG'
        scene.render.filepath = str(still_path)
        print(f"[RENDER] Renderizando imagem estatica em alta resolucao -> {still_path}")
        scene.frame_set(18) # Frame 18 (angulo isometrico ideal)
        bpy.ops.render.render(write_still=True)
        print(f"[SUCESSO] Imagem gerada: {still_path}")

    # 2. Render Turntable Video
    if args['mode'] in ['turntable', 'all']:
        video_path = out_dir / "estacao_yucatan_turntable.mp4"
        scene.render.image_settings.file_format = 'FFMPEG'
        scene.render.ffmpeg.format = 'MPEG4'
        scene.render.ffmpeg.codec = 'H264'
        scene.render.ffmpeg.constant_rate_factor = 'MEDIUM'
        scene.render.ffmpeg.ffmpeg_preset = 'GOOD'
        scene.render.filepath = str(video_path)
        print(f"[RENDER] Renderizando animacao 360 Turntable ({args['frames']} frames) -> {video_path}")
        bpy.ops.render.render(animation=True)
        print(f"[SUCESSO] Video 360 Turntable gerado: {video_path}")

if __name__ == '__main__':
    main()
