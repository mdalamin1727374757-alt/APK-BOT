extends Node3D
# Starter driving game: box-model vehicle with real VehicleBody3D physics.

const SPECS := {
	"bus":   {"size": Vector3(2.5, 2.4, 8.0), "mass": 6000.0, "force": 9000.0, "brake": 120.0},
	"truck": {"size": Vector3(2.5, 2.2, 7.0), "mass": 8000.0, "force": 11000.0, "brake": 160.0},
	"car":   {"size": Vector3(1.8, 1.0, 4.2), "mass": 1200.0, "force": 3500.0, "brake": 30.0},
	"bike":  {"size": Vector3(0.8, 0.9, 2.2), "mass": 250.0, "force": 800.0, "brake": 8.0},
	"world": {"size": Vector3(1.8, 1.0, 4.2), "mass": 1200.0, "force": 3500.0, "brake": 30.0},
}

var car: VehicleBody3D
var cam: Camera3D
var sun: DirectionalLight3D
var speed_label: Label
var lamps: Array[SpotLight3D] = []
var first_person := false
var spec: Dictionary
var kind := "bus"
var extras: Node

func _ready() -> void:
	kind = ProjectSettings.get_setting("game/vehicle", "bus")
	spec = SPECS.get(kind, SPECS["bus"])
	_actions()
	_world()
	_vehicle()
	_ui()
	extras = load("res://systems.gd").new()
	extras.game = self
	add_child(extras)

func _actions() -> void:
	var keys := {"gas": KEY_UP, "brake": KEY_DOWN, "left": KEY_LEFT, "right": KEY_RIGHT,
		"reverse": KEY_R, "camera": KEY_C, "lights": KEY_L}
	for action in keys:
		InputMap.add_action(action)
		var event := InputEventKey.new()
		event.physical_keycode = keys[action]
		InputMap.action_add_event(action, event)

func _box(parent: Node3D, size: Vector3, pos: Vector3, color: Color) -> void:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	box.material = mat
	mesh.mesh = box
	mesh.position = pos
	parent.add_child(mesh)

func _world() -> void:
	sun = DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, 30, 0)
	add_child(sun)
	var ground := StaticBody3D.new()
	var shape := CollisionShape3D.new()
	var slab := BoxShape3D.new()
	slab.size = Vector3(400, 1, 2000)
	shape.shape = slab
	ground.add_child(shape)
	ground.position.y = -0.5
	_box(ground, slab.size, Vector3.ZERO, Color(0.25, 0.45, 0.2))
	add_child(ground)
	_box(self, Vector3(12, 0.02, 2000), Vector3(0, 0.01, 0), Color(0.18, 0.18, 0.2))
	for i in range(-40, 41):
		_box(self, Vector3(0.2, 0.02, 4), Vector3(0, 0.03, i * 12.0), Color.WHITE)
		_box(self, Vector3(5, 4 + abs(i) % 5, 6), Vector3(14 if i % 2 == 0 else -14, 2, i * 22.0), Color(0.6, 0.5, 0.4))

func _vehicle() -> void:
	var size: Vector3 = spec["size"]
	car = VehicleBody3D.new()
	car.mass = spec["mass"]
	car.position = Vector3(3, 1.5, 0)
	car.center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
	car.center_of_mass = Vector3(0, -0.4, 0)
	var shape := CollisionShape3D.new()
	var hull := BoxShape3D.new()
	hull.size = size
	shape.shape = hull
	shape.position.y = size.y / 2
	car.add_child(shape)
	_box(car, size, Vector3(0, size.y / 2, 0), Color(0.85, 0.65, 0.05))
	_box(car, Vector3(size.x + 0.02, size.y * 0.3, size.z * 0.8), Vector3(0, size.y * 0.7, 0), Color(0.15, 0.25, 0.35))
	for front in [true, false]:
		for side in [-1.0, 1.0]:
			var wheel := VehicleWheel3D.new()
			wheel.position = Vector3(side * size.x / 2, 0.1, (1.0 if front else -1.0) * size.z * 0.36)
			wheel.wheel_radius = 0.5
			wheel.use_as_steering = front
			wheel.use_as_traction = not front
			wheel.wheel_rest_length = 0.25
			wheel.suspension_stiffness = 45.0
			wheel.suspension_max_force = car.mass * 8.0
			wheel.damping_compression = 2.0
			wheel.damping_relaxation = 3.0
			wheel.wheel_friction_slip = 3.0
			_box(wheel, Vector3(0.35, 0.9, 0.9), Vector3.ZERO, Color.BLACK)
			car.add_child(wheel)
	for side in [-0.8, 0.8]:
		var lamp := SpotLight3D.new()
		lamp.position = Vector3(side, 1.0, size.z / 2 + 0.1)
		lamp.rotation_degrees.y = 180
		lamp.spot_range = 40
		lamp.visible = false
		lamps.append(lamp)
		car.add_child(lamp)
	add_child(car)
	cam = Camera3D.new()
	cam.current = true
	add_child(cam)

func _ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	speed_label = Label.new()
	speed_label.position = Vector2(24, 16)
	speed_label.add_theme_font_size_override("font_size", 40)
	layer.add_child(speed_label)
	var view := Vector2(get_viewport().get_visible_rect().size)
	var buttons := {"left": [Vector2(20, view.y - 140), "<"], "right": [Vector2(160, view.y - 140), ">"],
		"brake": [Vector2(view.x - 280, view.y - 140), "BRAKE"], "gas": [Vector2(view.x - 140, view.y - 140), "GAS"],
		"reverse": [Vector2(view.x - 140, view.y - 260), "REV"], "camera": [Vector2(view.x - 140, 20), "CAM"],
		"lights": [Vector2(view.x - 280, 20), "LIGHT"]}
	for action in buttons:
		var touch := TouchScreenButton.new()
		var area := RectangleShape2D.new()
		area.size = Vector2(120, 100)
		touch.shape = area
		touch.position = buttons[action][0] + area.size / 2
		touch.action = action
		var panel := ColorRect.new()
		panel.color = Color(0, 0, 0, 0.45)
		panel.size = area.size
		panel.position = -area.size / 2
		panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var label := Label.new()
		label.text = buttons[action][1]
		label.size = area.size
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		panel.add_child(label)
		touch.add_child(panel)
		layer.add_child(touch)

func _physics_process(delta: float) -> void:
	var direction := -1.0 if Input.is_action_pressed("reverse") else 1.0
	car.engine_force = spec["force"] * direction * extras.power() if Input.is_action_pressed("gas") or Input.is_action_pressed("reverse") else 0.0
	car.brake = spec["brake"] if Input.is_action_pressed("brake") else 0.0
	var turn := Input.get_action_strength("left") - Input.get_action_strength("right")
	car.steering = move_toward(car.steering, turn * 0.5, delta * 1.5)
	if Input.is_action_just_pressed("camera"):
		first_person = not first_person
	if Input.is_action_just_pressed("lights"):
		for lamp in lamps:
			lamp.visible = not lamp.visible
		sun.light_energy = 0.15 if lamps[0].visible else 1.0
	var size: Vector3 = spec["size"]
	var offset := Vector3(0.5, size.y * 0.85, size.z / 2 + 0.05) if first_person else Vector3(0, size.y + 3, -size.z - 6)
	cam.global_position = car.to_global(offset)
	cam.look_at(car.to_global(Vector3(0.5 if first_person else 0.0, size.y * 0.7, size.z / 2 + 8)))
	speed_label.text = "%d km/h" % int(car.linear_velocity.length() * 3.6)
