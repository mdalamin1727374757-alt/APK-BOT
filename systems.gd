extends Node
# Traffic, signals, AI racers, missions, fuel/damage, weather, sound, save, graphics, walking, LAN play.

const SAVE := "user://save.cfg"
const COLORS := [Color(0.85, 0.65, 0.05), Color(0.8, 0.1, 0.1), Color(0.1, 0.3, 0.8), Color(0.1, 0.55, 0.2)]
const STOP_GAP := 150.0
const BUS_MODELS := [["City", 1.0, 1.0, 0], ["Coach", 1.25, 1.15, 500], ["Double Deck", 1.7, 0.85, 1500]]   # name, height, pull, price
const PRESETS := [["LOW", 0.5, false, Viewport.MSAA_DISABLED], ["MEDIUM", 0.75, false, Viewport.MSAA_DISABLED],
	["HIGH", 1.0, true, Viewport.MSAA_2X], ["ULTRA", 1.0, true, Viewport.MSAA_4X]]

var game: Node3D
var money := 0
var fuel := 100.0
var damage := 0.0
var color_index := 0
var preset := 1
var target := 1          # number of the next mission stop
var passengers := 0
var cargo := false
var traffic: Array[Node3D] = []
var rivals: Array[Node3D] = []
var npcs: Array[Node3D] = []
var walker: CharacterBody3D
var peers := {}          # multiplayer id -> Node3D
var bus_model := 0
var owned := 1          # how many bus models are unlocked
var level := 1
var done := 0           # missions finished in this level
var crashes := 0
var clock := 0.0
var last_velocity := Vector3.ZERO
var info: Label
var env: Environment
var rain: CPUParticles3D
var marker: Node3D
var doors: Node3D
var horn: AudioStreamPlayer
var engine_sound: AudioStreamPlayer
var signal_lamp: StandardMaterial3D
var address: LineEdit
var manual := false
var gear := 1
var clutch := false
var turn_signal := 0     # -1 left, 1 right
var indicators: Array[MeshInstance3D] = []
var wheel_model: Node3D
const GEAR_TOP := [0.0, 20.0, 35.0, 55.0, 80.0, 140.0]   # km/h

func _ready() -> void:
	load_game()
	_scenery()
	_traffic()
	_environment()
	_sounds()
	_hud()
	_cockpit()
	apply_graphics(preset)
	paint(color_index)
	use_model(bus_model)
	multiplayer.peer_disconnected.connect(_peer_left)

func _block(size: Vector3, pos: Vector3, color: Color, parent: Node = null) -> MeshInstance3D:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	box.material = mat
	mesh.mesh = box
	mesh.position = pos
	(parent if parent else game).add_child(mesh)
	return mesh

# Zones along the road: city (already built), village, highway, mountain.
func _scenery() -> void:
	for i in range(15):
		for side in [-12.0, 12.0]:
			_block(Vector3(4, 2.5, 4), Vector3(side * 2.2, 1.25, -500 - i * 20), Color(0.55, 0.3, 0.2))
			_block(Vector3(0.3, 1.0, 18), Vector3(side * 0.6, 0.5, 500 + i * 20), Color(0.7, 0.7, 0.72))
			_block(Vector3(12, 8 + i % 4 * 5, 12), Vector3(side * 3.0, 4, -820 - i * 12), Color(0.35, 0.33, 0.3))
	for i in range(1, 6):
		_block(Vector3(3, 0.1, 6), Vector3(8, 0.06, i * STOP_GAP), Color(0.2, 0.4, 0.9))
	marker = _block(Vector3(0.5, 8, 0.5), Vector3(8, 4, target_z()), Color(1, 0.9, 0))
	doors = _block(Vector3(0.1, 1.6, 1.2), Vector3(game.spec["size"].x / 2 + 0.06, 1.0, 1.5), Color(0.3, 0.3, 0.3), game.car)
	doors.visible = game.kind == "bus"
	if game.kind == "bike":           # stunt ramp
		var ramp := StaticBody3D.new()
		var shape := CollisionShape3D.new()
		var hull := BoxShape3D.new()
		hull.size = Vector3(3, 0.3, 8)
		shape.shape = hull
		ramp.add_child(shape)
		_block(hull.size, Vector3.ZERO, Color(0.9, 0.4, 0.1), ramp)
		ramp.position = Vector3(3, 0.6, 220)
		ramp.rotation_degrees.x = -10
		game.add_child(ramp)
	var pole := _block(Vector3(0.4, 1.2, 0.4), Vector3(7, 4, 100), Color.RED)
	signal_lamp = pole.mesh.material

func _traffic() -> void:
	for i in range(8):                # oncoming lane
		var other := AnimatableBody3D.new()
		var shape := CollisionShape3D.new()
		var hull := BoxShape3D.new()
		hull.size = Vector3(1.8, 1.4, 4)
		shape.shape = hull
		other.add_child(shape)
		_block(hull.size, Vector3.ZERO, COLORS[i % 4], other)
		other.position = Vector3(-3, 0.8, i * 60.0 - 100)
		game.add_child(other)
		traffic.append(other)
	if game.kind in ["car", "bike"]:
		for i in range(3):
			var rival := Node3D.new()
			_block(game.spec["size"], Vector3(0, 0.6, 0), COLORS[(i + 1) % 4], rival)
			rival.position = Vector3(0.5 - i * 2.0, 0, 5)
			rival.set_meta("speed", 18.0 + i * 3.0)
			game.add_child(rival)
			rivals.append(rival)
	if game.kind == "world":
		for i in range(10):
			var npc := Node3D.new()
			_block(Vector3(0.5, 1.7, 0.5), Vector3(0, 0.85, 0), COLORS[i % 4], npc)
			npc.position = Vector3(8.5 + i % 2, 0, i * 12.0)
			game.add_child(npc)
			npcs.append(npc)

func _environment() -> void:
	env = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.5, 0.7, 0.95)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.4, 0.4, 0.45)
	var node := WorldEnvironment.new()
	node.environment = env
	game.add_child(node)
	rain = CPUParticles3D.new()
	rain.amount = 600
	rain.emitting = false
	rain.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	rain.emission_box_extents = Vector3(20, 1, 20)
	rain.gravity = Vector3(0, -30, 0)
	var drop := BoxMesh.new()
	drop.size = Vector3(0.03, 0.4, 0.03)
	rain.mesh = drop
	game.add_child(rain)

func _tone(hz: float, loop: bool) -> AudioStreamPlayer:
	var wave := AudioStreamWAV.new()
	wave.mix_rate = 22050
	var data := PackedByteArray()
	for i in range(11025):
		data.append((40 if fmod(i * hz / 22050.0, 1.0) < 0.5 else -40) & 0xFF)
	wave.data = data
	if loop:
		wave.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wave.loop_end = 11025
	var player := AudioStreamPlayer.new()
	player.stream = wave
	add_child(player)
	return player

func _sounds() -> void:
	horn = _tone(392.0, false)
	engine_sound = _tone(60.0, true)
	engine_sound.volume_db = -18
	engine_sound.play()

func _hud() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	info = Label.new()
	info.position = Vector2(24, 70)
	layer.add_child(info)
	var row := HBoxContainer.new()
	row.position = Vector2(24, 100)
	layer.add_child(row)
	var items := {"HORN": horn.play, "RAIN": toggle_rain, "NIGHT": toggle_night, "GFX": next_preset,
		"FPS": toggle_fps, "GARAGE": garage, "SERVICE": service, "SAVE": save_game}
	if game.kind == "bus":
		items["BUS"] = next_bus
	if game.kind == "world":
		items["WALK"] = toggle_walk
	var drive := HBoxContainer.new()
	drive.position = Vector2(24, 220)
	layer.add_child(drive)
	var controls := {"A/M": func(): manual = not manual, "CLUTCH": func(): clutch = not clutch,
		"GEAR-": func(): shift(-1), "GEAR+": func(): shift(1),
		"<SIG": func(): indicate(-1), "SIG>": func(): indicate(1)}
	for text in controls:
		var button := Button.new()
		button.text = text
		button.custom_minimum_size = Vector2(90, 44)
		button.focus_mode = Control.FOCUS_NONE
		button.pressed.connect(controls[text])
		drive.add_child(button)
	for text in items:
		var button := Button.new()
		button.text = text
		button.custom_minimum_size = Vector2(90, 48)
		button.focus_mode = Control.FOCUS_NONE
		button.pressed.connect(items[text])
		row.add_child(button)
	var net := HBoxContainer.new()
	net.position = Vector2(24, 160)
	layer.add_child(net)
	address = LineEdit.new()
	address.placeholder_text = "Host IP (LAN)"
	address.custom_minimum_size = Vector2(220, 44)
	net.add_child(address)
	for pair in [["HOST", func(): host()], ["JOIN", func(): join(address.text)]]:
		var button := Button.new()
		button.text = pair[0]
		button.custom_minimum_size = Vector2(90, 44)
		button.focus_mode = Control.FOCUS_NONE
		button.pressed.connect(pair[1])
		net.add_child(button)

func power() -> float:
	if fuel <= 0.0 or walker or (manual and clutch):
		return 0.0
	var pull := 1.0 - damage / 200.0
	if game.kind == "bus":
		pull *= BUS_MODELS[bus_model][2]
	if manual:      # low gears pull harder but run out of speed
		if game.car.linear_velocity.length() * 3.6 >= GEAR_TOP[gear]:
			return 0.0
		pull *= 1.5 - 0.2 * gear
	return pull

func shift(step: int) -> void:
	if not manual or clutch:     # in manual mode the clutch must be pressed to shift
		gear = clampi(gear + step, 1, 5)

func indicate(side: int) -> void:
	turn_signal = 0 if turn_signal == side else side

# Dashboard and steering wheel seen from the driver camera; blinking indicator lamps.
func _cockpit() -> void:
	var size: Vector3 = game.spec["size"]
	var eye := size.y * 0.85
	_block(Vector3(size.x * 0.9, 0.12, 0.4), Vector3(0, eye - 0.42, size.z / 2 + 0.45), Color(0.08, 0.08, 0.1), game.car)
	wheel_model = Node3D.new()
	wheel_model.position = Vector3(0.5 if size.x > 1.0 else 0.0, eye - 0.32, size.z / 2 + 0.4)
	game.car.add_child(wheel_model)
	var ring := MeshInstance3D.new()
	var torus := TorusMesh.new()
	torus.inner_radius = 0.13
	torus.outer_radius = 0.17
	ring.mesh = torus
	ring.rotation_degrees.x = 90
	wheel_model.add_child(ring)
	_block(Vector3(0.3, 0.03, 0.03), Vector3.ZERO, Color.BLACK, wheel_model)
	for side in [-1, 1]:            # +x is the driver's left
		var lamp := _block(Vector3(0.25, 0.2, 0.1), Vector3(-side * size.x * 0.42, 0.8, -size.z / 2 - 0.06), Color.ORANGE, game.car)
		lamp.set_meta("side", side)
		lamp.visible = false
		indicators.append(lamp)

func target_z() -> float:
	return ((target - 1) % 5 + 1) * STOP_GAP

func toggle_rain() -> void:
	rain.emitting = not rain.emitting
	env.fog_enabled = rain.emitting
	env.fog_density = 0.015

func toggle_night() -> void:
	var night: bool = game.sun.light_energy > 0.5
	game.sun.light_energy = 0.1 if night else 1.0
	env.background_color = Color(0.03, 0.04, 0.1) if night else Color(0.5, 0.7, 0.95)

func apply_graphics(index: int) -> void:
	preset = index % PRESETS.size()
	get_viewport().scaling_3d_scale = PRESETS[preset][1]
	game.sun.shadow_enabled = PRESETS[preset][2]
	get_viewport().msaa_3d = PRESETS[preset][3]

func next_preset() -> void:
	apply_graphics(preset + 1)

func toggle_fps() -> void:
	Engine.max_fps = 30 if Engine.max_fps != 30 else 60

func paint(index: int) -> void:
	color_index = index % COLORS.size()
	for child in game.car.get_children():
		if child is MeshInstance3D and child != doors:
			child.mesh.material.albedo_color = COLORS[color_index]
			break

func garage() -> void:          # repaint costs money
	if money >= 100:
		money -= 100
		paint(color_index + 1)

func service() -> void:
	fuel = 100.0
	damage = 0.0

func use_model(index: int) -> void:
	bus_model = index
	if game.kind != "bus":
		return
	var height: float = BUS_MODELS[index][1]
	for child in game.car.get_children():     # first two meshes are the body and windows
		if child is MeshInstance3D and child.mesh is BoxMesh and child.mesh.size.z > 5.0:
			child.scale.y = height
			child.position.y = (game.spec["size"].y * (0.5 if child.mesh.size.y > 1.5 else 0.7)) * height

func next_bus() -> void:      # buys the next model once, then cycles through owned ones
	if game.kind != "bus":
		return
	if owned < BUS_MODELS.size() and money >= BUS_MODELS[owned][3]:
		money -= BUS_MODELS[owned][3]
		owned += 1
		use_model(owned - 1)
	else:
		use_model((bus_model + 1) % owned)
	save_game()

func mission_done() -> void:    # career: five missions per level, with a bonus
	done += 1
	if done >= 5:
		done = 0
		level += 1
		money += 100 * level

func save_game() -> void:
	var file := ConfigFile.new()
	for key in ["money", "fuel", "damage", "color_index", "preset", "target", "passengers", "cargo", "bus_model", "owned", "level", "done"]:
		file.set_value("game", key, get(key))
	file.save(SAVE)

func load_game() -> void:
	var file := ConfigFile.new()
	if file.load(SAVE) == OK:
		for key in file.get_section_keys("game"):
			set(key, file.get_value("game", key))

func arrive() -> void:          # called when the vehicle stops at the marked bay
	if game.kind == "truck":
		if cargo:
			money += 300
		cargo = not cargo
	elif game.kind == "bus":
		var leaving := randi_range(0, passengers)
		money += leaving * 20        # tickets
		passengers = passengers - leaving + randi_range(1, 8)
		var tween := create_tween()
		tween.tween_property(doors, "position:z", 2.8, 0.6)
		tween.tween_interval(1.0)
		tween.tween_property(doors, "position:z", 1.5, 0.6)
	else:
		money += 50                  # checkpoint
	mission_done()
	target += 1
	marker.position.z = target_z()
	save_game()

func toggle_walk() -> void:
	if walker:
		if walker.global_position.distance_to(game.car.global_position) < 6.0:
			walker.queue_free()
			walker = null
		return
	walker = CharacterBody3D.new()
	var shape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.height = 1.7
	capsule.radius = 0.35
	shape.shape = capsule
	shape.position.y = 0.85
	walker.add_child(shape)
	_block(Vector3(0.5, 1.7, 0.4), Vector3(0, 0.85, 0), Color.ORANGE, walker)
	walker.position = game.car.to_global(Vector3(game.spec["size"].x / 2 + 1.5, 0.5, 0))
	game.add_child(walker)

func host(port := 24555) -> Error:
	var peer := ENetMultiplayerPeer.new()
	var error := peer.create_server(port, 8)
	if error == OK:
		multiplayer.multiplayer_peer = peer
	return error

func join(ip: String, port := 24555) -> Error:
	var peer := ENetMultiplayerPeer.new()
	var error := peer.create_client(ip if ip else "127.0.0.1", port)
	if error == OK:
		multiplayer.multiplayer_peer = peer
	return error

@rpc("any_peer", "unreliable_ordered")
func sync_vehicle(place: Transform3D) -> void:
	var id := multiplayer.get_remote_sender_id()
	if not peers.has(id):
		var ghost := Node3D.new()
		_block(game.spec["size"], Vector3(0, game.spec["size"].y / 2, 0), Color(0.6, 0.2, 0.8), ghost)
		game.add_child(ghost)
		peers[id] = ghost
	peers[id].transform = place

func _peer_left(id: int) -> void:
	if peers.has(id):
		peers[id].queue_free()
		peers.erase(id)

func _physics_process(delta: float) -> void:
	clock += delta
	var car: VehicleBody3D = game.car
	var speed := car.linear_velocity.length()
	var red := fmod(clock, 20.0) > 12.0
	signal_lamp.albedo_color = Color.RED if red else Color.GREEN
	for other in traffic:
		if not (red and other.position.z > 100 and other.position.z < 108):
			other.position.z -= 10.0 * delta
		if other.position.z < car.position.z - 100:
			other.position.z += 480
	for rival in rivals:
		rival.position.z += rival.get_meta("speed") * delta
	for npc in npcs:
		npc.position.z = fposmod(npc.position.z + delta * 1.2, 120.0)
	fuel = max(0.0, fuel - speed * delta * 0.01)
	var jolt := (car.linear_velocity - last_velocity).length()
	if jolt > 6.0 and clock > 2.0:
		damage = min(100.0, damage + jolt)
		crashes += 1
	last_velocity = car.linear_velocity
	engine_sound.pitch_scale = 1.0 + speed / 15.0
	if speed < 0.5 and Vector2(car.position.x - 8, car.position.z - target_z()).length() < 6.0:
		arrive()
	if game.kind == "car" and Input.is_key_pressed(KEY_SPACE):   # drift: rear grip drops
		_rear_grip(1.0)
	else:
		_rear_grip(3.0)
	if game.kind == "bike":      # keep the bike upright
		car.rotation.z = lerp_angle(car.rotation.z, -car.steering * 0.3, 0.2)
		car.angular_velocity.z = 0.0
	if walker:
		var move := Vector3(Input.get_axis("right", "left"), 0, Input.get_axis("brake", "gas"))
		walker.velocity = Vector3(move.x * 4, walker.velocity.y - 20 * delta, move.z * 4)
		walker.move_and_slide()
		car.brake = game.spec["brake"]
		game.cam.global_position = walker.global_position + Vector3(0, 4, -7)
		game.cam.look_at(walker.global_position + Vector3(0, 1, 0))
	wheel_model.rotation.z = -car.steering * 3.0
	for lamp in indicators:
		lamp.visible = lamp.get_meta("side") == turn_signal and fmod(clock, 0.8) < 0.4
	rain.position = car.position + Vector3(0, 12, 0)
	var goal := "Cargo " + ("delivery" if cargo else "pickup") if game.kind == "truck" else "Stop"
	var place := 1
	for rival in rivals:
		if rival.position.z > car.position.z:
			place += 1
	info.text = "Tk %d | Fuel %d%% | Damage %d%% | %s: %d m | %s%s%s" % [money, fuel, damage, goal,
		int(target_z() - car.position.z), PRESETS[preset][0],
		" | Passengers %d" % passengers if game.kind == "bus" else "",
		" | Position %d/4" % place if rivals else ""]
	info.text += " | Level %d (%d/5) | Crash %d" % [level, done, crashes]
	info.text += " | " + ("Gear %d%s" % [gear, " (clutch)" if clutch else ""] if manual else "AUTO")
	if multiplayer.multiplayer_peer is ENetMultiplayerPeer \
			and multiplayer.multiplayer_peer.get_connection_status() == MultiplayerPeer.CONNECTION_CONNECTED:
		sync_vehicle.rpc(car.transform)

func _rear_grip(value: float) -> void:
	for child in game.car.get_children():
		if child is VehicleWheel3D and child.use_as_traction:
			child.wheel_friction_slip = value
