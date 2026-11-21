{
	"patcher": {
		"fileversion": 1,
		"appversion": {
			"major": 8,
			"minor": 6,
			"revision": 0,
			"architecture": "x64",
			"modernui": 1
		},
		"classnamespace": "box",
		"rect": [
			80.0,
			80.0,
			980.0,
			820.0
		],
		"openrect": [
			0.0,
			0.0,
			0.0,
			0.0
		],
		"bglocked": 0,
		"openinpresentation": 0,
		"default_fontsize": 12.0,
		"default_fontface": 0,
		"default_fontname": "Arial",
		"gridonopen": 1,
		"gridsize": [
			15.0,
			15.0
		],
		"gridsnaponopen": 1,
		"objectsnaponopen": 1,
		"statusbarvisible": 2,
		"toolbarvisible": 1,
		"boxes": [
			{
				"box": {
					"id": "obj-1",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						20,
						12,
						400,
						30
					],
					"text": "mp3encode~ / mp3decode~",
					"fontsize": 20.0,
					"fontface": 1
				}
			},
			{
				"box": {
					"id": "obj-2",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						20,
						44,
						900,
						34
					],
					"text": "Codec type MP3 temps réel : on manipule le domaine compressé (32 sous-bandes x 18 raies MDCT quantifiées). Tout ce qui se passe entre les deux objets s'entend comme un MP3 abîmé."
				}
			},
			{
				"box": {
					"id": "obj-3",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						20,
						90,
						70,
						22
					],
					"text": "loadbang",
					"outlettype": [
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-4",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						20,
						120,
						133,
						22
					],
					"text": "loop 1, startloop",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-5",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						160,
						90,
						210,
						22
					],
					"text": "buffer~ mp3demo drumLoop.aif",
					"outlettype": [
						"float",
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-6",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						20,
						150,
						56,
						22
					],
					"text": "sig~ 1",
					"outlettype": [
						"signal"
					]
				}
			},
			{
				"box": {
					"id": "obj-7",
					"maxclass": "newobj",
					"numinlets": 3,
					"numoutlets": 2,
					"patching_rect": [
						20,
						180,
						119,
						22
					],
					"text": "groove~ mp3demo",
					"outlettype": [
						"signal",
						"signal"
					]
				}
			},
			{
				"box": {
					"id": "obj-8",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						160,
						180,
						56,
						22
					],
					"text": "adc~ 1",
					"outlettype": [
						"signal"
					]
				}
			},
			{
				"box": {
					"id": "obj-9",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						250,
						150,
						220,
						20
					],
					"text": "source : 1 = boucle, 2 = micro"
				}
			},
			{
				"box": {
					"id": "obj-10",
					"maxclass": "number",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						160,
						150,
						50,
						22
					],
					"outlettype": [
						"",
						"bang"
					],
					"minimum": 1,
					"maximum": 2,
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-11",
					"maxclass": "newobj",
					"numinlets": 3,
					"numoutlets": 1,
					"patching_rect": [
						20,
						215,
						105,
						22
					],
					"text": "selector~ 2 1",
					"outlettype": [
						"signal"
					]
				}
			},
			{
				"box": {
					"id": "obj-12",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 32,
					"patching_rect": [
						20,
						300,
						420,
						22
					],
					"text": "mp3encode~ 32",
					"outlettype": [
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal"
					]
				}
			},
			{
				"box": {
					"id": "obj-13",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						480,
						90,
						260,
						20
					],
					"text": "réglages de compression (attributs)",
					"fontface": 1
				}
			},
			{
				"box": {
					"id": "obj-14",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						115,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "bitrate",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-15",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						141,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "lowpass",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-16",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						167,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "mask",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-17",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						193,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "ath",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-18",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						219,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "sfscale",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-19",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						245,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "psy",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-20",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						271,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "reservoir",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-21",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						297,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "bypass",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-22",
					"maxclass": "attrui",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						480,
						323,
						210,
						22
					],
					"outlettype": [
						""
					],
					"attr": "freeze",
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-23",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						700,
						115,
						75,
						22
					],
					"text": "bitrate 8",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-24",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						780,
						115,
						75,
						22
					],
					"text": "bitrate 16",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-25",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						860,
						115,
						75,
						22
					],
					"text": "bitrate 32",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-26",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						700,
						141,
						75,
						22
					],
					"text": "bitrate 64",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-27",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						780,
						141,
						75,
						22
					],
					"text": "bitrate 128",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-28",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						860,
						141,
						75,
						22
					],
					"text": "bitrate 320",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-29",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						700,
						175,
						42,
						22
					],
					"text": "info",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-30",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						745,
						175,
						49,
						22
					],
					"text": "reset",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-31",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						700,
						200,
						250,
						34
					],
					"text": "info : bits utilisés, réservoir, gain global... dans la console"
				}
			},
			{
				"box": {
					"id": "obj-32",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						700,
						240,
						260,
						70
					],
					"text": "mask : + = plus de bruit autorisé\nath : + = on jette plus de raies faibles\npsy 0 : gain global seul (bruit plat)\nfreeze : répète le dernier granule"
				}
			},
			{
				"box": {
					"id": "obj-33",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						480,
						360,
						200,
						20
					],
					"text": "remappage des bandes",
					"fontface": 1
				}
			},
			{
				"box": {
					"id": "obj-34",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						480,
						385,
						49,
						22
					],
					"text": "clear",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-35",
					"maxclass": "button",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						540,
						385,
						22,
						22
					],
					"outlettype": [
						"bang"
					],
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-36",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						565,
						385,
						70,
						20
					],
					"text": "identité"
				}
			},
			{
				"box": {
					"id": "obj-37",
					"maxclass": "button",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						640,
						385,
						22,
						22
					],
					"outlettype": [
						"bang"
					],
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-38",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						665,
						385,
						60,
						20
					],
					"text": "inverse"
				}
			},
			{
				"box": {
					"id": "obj-39",
					"maxclass": "button",
					"numinlets": 1,
					"numoutlets": 1,
					"patching_rect": [
						730,
						385,
						22,
						22
					],
					"outlettype": [
						"bang"
					],
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-40",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						755,
						385,
						60,
						20
					],
					"text": "hasard"
				}
			},
			{
				"box": {
					"id": "obj-41",
					"maxclass": "number",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						820,
						385,
						50,
						22
					],
					"outlettype": [
						"",
						"bang"
					],
					"parameter_enable": 0
				}
			},
			{
				"box": {
					"id": "obj-42",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						875,
						385,
						70,
						20
					],
					"text": "décalage"
				}
			},
			{
				"box": {
					"id": "obj-43",
					"maxclass": "newobj",
					"numinlets": 32,
					"numoutlets": 33,
					"patching_rect": [
						20,
						450,
						420,
						22
					],
					"text": "matrix~ 32 32",
					"outlettype": [
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"signal",
						"list"
					]
				}
			},
			{
				"box": {
					"id": "obj-44",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						540,
						415,
						49,
						22
					],
					"text": "t b b",
					"outlettype": [
						"bang",
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-45",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 3,
					"patching_rect": [
						540,
						440,
						70,
						22
					],
					"text": "uzi 32 0",
					"outlettype": [
						"bang",
						"bang",
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-46",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						540,
						465,
						70,
						22
					],
					"text": "$1 $1 1.",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-47",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						640,
						415,
						49,
						22
					],
					"text": "t b b",
					"outlettype": [
						"bang",
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-48",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 3,
					"patching_rect": [
						640,
						440,
						70,
						22
					],
					"text": "uzi 32 0",
					"outlettype": [
						"bang",
						"bang",
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-49",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						640,
						465,
						49,
						22
					],
					"text": "t i i",
					"outlettype": [
						"int",
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-50",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						680,
						490,
						49,
						22
					],
					"text": "!- 31",
					"outlettype": [
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-51",
					"maxclass": "newobj",
					"numinlets": 3,
					"numoutlets": 1,
					"patching_rect": [
						640,
						515,
						91,
						22
					],
					"text": "pack i i 1.",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-52",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						730,
						415,
						49,
						22
					],
					"text": "t b b",
					"outlettype": [
						"bang",
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-53",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 3,
					"patching_rect": [
						730,
						440,
						70,
						22
					],
					"text": "uzi 32 0",
					"outlettype": [
						"bang",
						"bang",
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-54",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						730,
						465,
						49,
						22
					],
					"text": "t i b",
					"outlettype": [
						"int",
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-55",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						790,
						490,
						77,
						22
					],
					"text": "random 32",
					"outlettype": [
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-56",
					"maxclass": "newobj",
					"numinlets": 3,
					"numoutlets": 1,
					"patching_rect": [
						730,
						515,
						91,
						22
					],
					"text": "pack i i 1.",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-57",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 3,
					"patching_rect": [
						820,
						415,
						63,
						22
					],
					"text": "t b i b",
					"outlettype": [
						"bang",
						"int",
						"bang"
					]
				}
			},
			{
				"box": {
					"id": "obj-58",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 3,
					"patching_rect": [
						820,
						440,
						70,
						22
					],
					"text": "uzi 32 0",
					"outlettype": [
						"bang",
						"bang",
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-59",
					"maxclass": "newobj",
					"numinlets": 1,
					"numoutlets": 2,
					"patching_rect": [
						820,
						465,
						49,
						22
					],
					"text": "t i i",
					"outlettype": [
						"int",
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-60",
					"maxclass": "newobj",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						860,
						490,
						40,
						22
					],
					"text": "+ 0",
					"outlettype": [
						"int"
					]
				}
			},
			{
				"box": {
					"id": "obj-61",
					"maxclass": "newobj",
					"numinlets": 3,
					"numoutlets": 1,
					"patching_rect": [
						820,
						515,
						91,
						22
					],
					"text": "pack i i 1.",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-62",
					"maxclass": "newobj",
					"numinlets": 32,
					"numoutlets": 1,
					"patching_rect": [
						20,
						560,
						420,
						22
					],
					"text": "mp3decode~ 32",
					"outlettype": [
						"signal"
					]
				}
			},
			{
				"box": {
					"id": "obj-63",
					"maxclass": "message",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						460,
						560,
						63,
						22
					],
					"text": "latency",
					"outlettype": [
						""
					]
				}
			},
			{
				"box": {
					"id": "obj-64",
					"maxclass": "live.gain~",
					"numinlets": 2,
					"numoutlets": 5,
					"patching_rect": [
						20,
						600,
						48,
						136
					],
					"outlettype": [
						"signal",
						"signal",
						"",
						"float",
						"list"
					],
					"parameter_enable": 1,
					"saved_attribute_attributes": {
						"valueof": {
							"parameter_longname": "mp3 gain",
							"parameter_shortname": "gain",
							"parameter_type": 0,
							"parameter_mmin": -70.0,
							"parameter_mmax": 6.0,
							"parameter_initial": [
								-12.0
							],
							"parameter_initial_enable": 1,
							"parameter_unitstyle": 4
						}
					},
					"varname": "mp3gain"
				}
			},
			{
				"box": {
					"id": "obj-65",
					"maxclass": "ezdac~",
					"numinlets": 2,
					"numoutlets": 0,
					"patching_rect": [
						20,
						750,
						45,
						45
					]
				}
			},
			{
				"box": {
					"id": "obj-66",
					"maxclass": "spectroscope~",
					"numinlets": 2,
					"numoutlets": 1,
					"patching_rect": [
						100,
						600,
						340,
						136
					],
					"outlettype": [
						"float"
					]
				}
			},
			{
				"box": {
					"id": "obj-67",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						100,
						745,
						340,
						20
					],
					"text": "latence totale : 2208 échantillons (50 ms à 44,1 kHz)"
				}
			},
			{
				"box": {
					"id": "obj-68",
					"maxclass": "comment",
					"numinlets": 1,
					"numoutlets": 0,
					"patching_rect": [
						480,
						560,
						470,
						80
					],
					"text": "Astuces : [*~] sur une bande = égaliseur dans le domaine compressé ; [delay~ 576] sur une bande = granule en retard ; [sah~] / freeze = gel spectral ; inverser le signe des raies = repliement. Pour la stéréo : une paire encodeur/décodeur par canal."
				}
			}
		],
		"lines": [
			{
				"patchline": {
					"source": [
						"obj-3",
						0
					],
					"destination": [
						"obj-4",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-4",
						0
					],
					"destination": [
						"obj-7",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-6",
						0
					],
					"destination": [
						"obj-7",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-7",
						0
					],
					"destination": [
						"obj-11",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-8",
						0
					],
					"destination": [
						"obj-11",
						2
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-10",
						0
					],
					"destination": [
						"obj-11",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-11",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-14",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-15",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-16",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-17",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-18",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-19",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-20",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-21",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-22",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-23",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-24",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-25",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-26",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-27",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-28",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-29",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-30",
						0
					],
					"destination": [
						"obj-12",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						0
					],
					"destination": [
						"obj-43",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						1
					],
					"destination": [
						"obj-43",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						2
					],
					"destination": [
						"obj-43",
						2
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						3
					],
					"destination": [
						"obj-43",
						3
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						4
					],
					"destination": [
						"obj-43",
						4
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						5
					],
					"destination": [
						"obj-43",
						5
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						6
					],
					"destination": [
						"obj-43",
						6
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						7
					],
					"destination": [
						"obj-43",
						7
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						8
					],
					"destination": [
						"obj-43",
						8
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						9
					],
					"destination": [
						"obj-43",
						9
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						10
					],
					"destination": [
						"obj-43",
						10
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						11
					],
					"destination": [
						"obj-43",
						11
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						12
					],
					"destination": [
						"obj-43",
						12
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						13
					],
					"destination": [
						"obj-43",
						13
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						14
					],
					"destination": [
						"obj-43",
						14
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						15
					],
					"destination": [
						"obj-43",
						15
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						16
					],
					"destination": [
						"obj-43",
						16
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						17
					],
					"destination": [
						"obj-43",
						17
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						18
					],
					"destination": [
						"obj-43",
						18
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						19
					],
					"destination": [
						"obj-43",
						19
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						20
					],
					"destination": [
						"obj-43",
						20
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						21
					],
					"destination": [
						"obj-43",
						21
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						22
					],
					"destination": [
						"obj-43",
						22
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						23
					],
					"destination": [
						"obj-43",
						23
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						24
					],
					"destination": [
						"obj-43",
						24
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						25
					],
					"destination": [
						"obj-43",
						25
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						26
					],
					"destination": [
						"obj-43",
						26
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						27
					],
					"destination": [
						"obj-43",
						27
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						28
					],
					"destination": [
						"obj-43",
						28
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						29
					],
					"destination": [
						"obj-43",
						29
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						30
					],
					"destination": [
						"obj-43",
						30
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-12",
						31
					],
					"destination": [
						"obj-43",
						31
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-3",
						0
					],
					"destination": [
						"obj-44",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-35",
						0
					],
					"destination": [
						"obj-44",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-44",
						1
					],
					"destination": [
						"obj-34",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-44",
						0
					],
					"destination": [
						"obj-45",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-45",
						2
					],
					"destination": [
						"obj-46",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-46",
						0
					],
					"destination": [
						"obj-43",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-34",
						0
					],
					"destination": [
						"obj-43",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-37",
						0
					],
					"destination": [
						"obj-47",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-47",
						1
					],
					"destination": [
						"obj-34",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-47",
						0
					],
					"destination": [
						"obj-48",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-48",
						2
					],
					"destination": [
						"obj-49",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-49",
						1
					],
					"destination": [
						"obj-50",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-50",
						0
					],
					"destination": [
						"obj-51",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-49",
						0
					],
					"destination": [
						"obj-51",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-51",
						0
					],
					"destination": [
						"obj-43",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-39",
						0
					],
					"destination": [
						"obj-52",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-52",
						1
					],
					"destination": [
						"obj-34",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-52",
						0
					],
					"destination": [
						"obj-53",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-53",
						2
					],
					"destination": [
						"obj-54",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-54",
						1
					],
					"destination": [
						"obj-55",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-55",
						0
					],
					"destination": [
						"obj-56",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-54",
						0
					],
					"destination": [
						"obj-56",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-56",
						0
					],
					"destination": [
						"obj-43",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-41",
						0
					],
					"destination": [
						"obj-57",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-57",
						2
					],
					"destination": [
						"obj-34",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-57",
						1
					],
					"destination": [
						"obj-60",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-57",
						0
					],
					"destination": [
						"obj-58",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-58",
						2
					],
					"destination": [
						"obj-59",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-59",
						1
					],
					"destination": [
						"obj-60",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-60",
						0
					],
					"destination": [
						"obj-61",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-59",
						0
					],
					"destination": [
						"obj-61",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-61",
						0
					],
					"destination": [
						"obj-43",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						0
					],
					"destination": [
						"obj-62",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						1
					],
					"destination": [
						"obj-62",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						2
					],
					"destination": [
						"obj-62",
						2
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						3
					],
					"destination": [
						"obj-62",
						3
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						4
					],
					"destination": [
						"obj-62",
						4
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						5
					],
					"destination": [
						"obj-62",
						5
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						6
					],
					"destination": [
						"obj-62",
						6
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						7
					],
					"destination": [
						"obj-62",
						7
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						8
					],
					"destination": [
						"obj-62",
						8
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						9
					],
					"destination": [
						"obj-62",
						9
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						10
					],
					"destination": [
						"obj-62",
						10
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						11
					],
					"destination": [
						"obj-62",
						11
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						12
					],
					"destination": [
						"obj-62",
						12
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						13
					],
					"destination": [
						"obj-62",
						13
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						14
					],
					"destination": [
						"obj-62",
						14
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						15
					],
					"destination": [
						"obj-62",
						15
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						16
					],
					"destination": [
						"obj-62",
						16
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						17
					],
					"destination": [
						"obj-62",
						17
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						18
					],
					"destination": [
						"obj-62",
						18
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						19
					],
					"destination": [
						"obj-62",
						19
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						20
					],
					"destination": [
						"obj-62",
						20
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						21
					],
					"destination": [
						"obj-62",
						21
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						22
					],
					"destination": [
						"obj-62",
						22
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						23
					],
					"destination": [
						"obj-62",
						23
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						24
					],
					"destination": [
						"obj-62",
						24
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						25
					],
					"destination": [
						"obj-62",
						25
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						26
					],
					"destination": [
						"obj-62",
						26
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						27
					],
					"destination": [
						"obj-62",
						27
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						28
					],
					"destination": [
						"obj-62",
						28
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						29
					],
					"destination": [
						"obj-62",
						29
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						30
					],
					"destination": [
						"obj-62",
						30
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-43",
						31
					],
					"destination": [
						"obj-62",
						31
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-63",
						0
					],
					"destination": [
						"obj-62",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-62",
						0
					],
					"destination": [
						"obj-64",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-62",
						0
					],
					"destination": [
						"obj-64",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-64",
						0
					],
					"destination": [
						"obj-65",
						0
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-64",
						1
					],
					"destination": [
						"obj-65",
						1
					]
				}
			},
			{
				"patchline": {
					"source": [
						"obj-62",
						0
					],
					"destination": [
						"obj-66",
						0
					]
				}
			}
		],
		"dependency_cache": [],
		"autosave": 0
	}
}