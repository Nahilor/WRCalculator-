-- <pre>
-- If you are looking for removed items, go to Module:WRItemData/data/removed
-- If you are looking for League PC items, go to Module:ItemData/data or Module:ItemData/data/removed
return {
	["Abyssal Mask"] = {
		["id"]				= 2704,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 10,
			["hp"]				= 350,
			["mr"]				= 45,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Unmake",
               	["unique"]		= true,
                ["description"] = "{{as|Magic damage}} against enemy champions within {{tt|650 units|center to edge}} of you is increased by {{as|12%|magic damage}}."
            },
		},
		["recipe"]			= {"Kindlegem", "Negatron Cloak"},
		["buy"]				= 2400,
	},
	["Actualizer"] = {
        ["id"]                  = 0000,
		["type"]			= {"Special"},
		["itemlimit"]		= "Active",
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
		},
        ["stats"] = {
            ["ap"]             = 80,
            ["mana"]           = 400,
            ["ah"]			   = 10,
        },
        ["effects"] = {
        	["act"]				= {   
        		["name"]		= "Realm of Heavenly Emperor",
               	["unique"]		= true,
               	["description"]	= "For 8 seconds, your spells cost 100% more mana; you gain 15% {{as|(|mana}}{{as|+{{fd|0.3}}% per 100 '''bonus''' mana)}} increased {{WRtip|ability damage}}, {{WRtip|healing}}, and {{WRtip|shielding}}; and your basic ability cooldowns progress 30% faster.",
               	["cd"]			= "60"
            },
        },
        ["recipe"]              = {"Lost Chapter", "Blasting Wand"},
        ["buy"]                 = 3000,
    },
	["Aether Wisp"] = {
		["id"]				= 2105,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 35,
			["ms"]				= 4,
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 950,
	},
	["Amplifying Tome"] = {
		["id"]				= 2104,	
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 20,
		},
		["buy"]				= 500,
	},
	["Amaranth's Twinguard"] = {
		["id"]				= 2362,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]          = 300,
			["armor"]			= 50,
			["mr"]				= 50,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Endurance",
               	["unique"]		= true,
                ["description"] = "Gain a stack of endurance for each second [[Combat status|in combat]] with enemy champions, stacking up to 5 times. At '''maximum''' stacks, you gain {{sti|20% size}}, {{sti|20% tenacity}}, and 30% '''bonus''' {{as|{{sti|armor}}}} and {{as|{{sti|magic resist}}}} until the end of combat.",
            },
		},
		["recipe"]			= {"Giant's Belt", "Negatron Cloak", "Chain Vest"},
		["buy"]				= 3200,

	},
	["Archangel's Staff"] = {
		["id"]				= 2142,
		["tier"]			= 3,
		["type"]			= "=>Seraph's Embrace",
		["itemlimit"]		= "Tear of the Goddess",
		["itemlimit2"]		= "Lifeline",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 25,
			["ap"]				= 60,
			["mana"]			= 500,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|'''bonus''' ability power}} equal to {{as|1% '''maximum''' mana}}. Refunds {{as|25% of mana spent}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Mana Charge",
               	["unique"]		= true,
               	["description"]	= "Generates a charge every {{fd|3.3}} seconds, up to 3 charges. Each mana expenditure consumes a charge and grants {{as|+14 mana}}, stacking up to {{as|700 mana}}.",
            },
        	["pass3"]			= {
               	["description"]	= "Transforms into {{WRi|Seraph's Embrace}} at {{as|+700 mana}}.",
            },
		},
		["recipe"]			= {"Tear of the Goddess", "Lost Chapter", "Fiendish Codex"},
		["buy"]				= 3000,
	},
	["Ardent Censer"] = {
		["id"]				= 2352,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 50,
			["mp5"]             = 50,
            ["hsp"]             = 8,
            ["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Censer",
               	["unique"]		= true,
               	["description"]	=  "when you {{WRtip|heal}} or {{WRtip|shield}} an allied champion other than yourself, for the next 6 seconds, you and the ally gain {{as|30% '''bonus''' attack speed}} and deal {{as|25 '''bonus''' magic damage}} whenever you attack",
            },
		},
		["recipe"]			= {"Aether Wisp", "Forbidden Idol",},
		["buy"]				= 2400,
	},
    ["Armorcrusher Boots"] = {
		["id"]				= 2418,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 20,
			["msflat"]			= "=>Boots of Dynamism",
			["armpenflat"]		= 10,
			["armpen"]			= 6,
		},
		["effects"]			= {
           	["pass"]			= {
        		["name"]		= "Cloudwalker",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|20 '''bonus''' movement speed}} out of combat.",
            },
		},
		["recipe"]			= {"Boots of Dynamism"},
		["buy"]				= 2200,
	},
    ["Armored Advance"] = {
		["id"]				= 2414,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= "=>Plated Steelcaps",
			["msflat"]			= "=>Plated Steelcaps",
			["armor"]			= 35,
		},
		["effects"]			= {
            ["pass"]            = "=>Plated Steelcaps",
            ["pass2"]			= {
            	["name"]	= "Noxian Endurance",
            	["unique"]	= true,
            	["description"] = "Taking {{as|physical damage}} from champions grants you a {{WRtip|shield}} that absorbs {{pp|20 to 140 for 15|color=pd}} {{as|(+ 5% '''maximum''' health)}} {{as|physical damage}} for 5 seconds.",
            	["cd"]			= "12",
            },
		},
		["recipe"]			= {"Plated Steelcaps"},
		["buy"]				= 2200,
	},
    ["Atma's Reckoning"] = {
        ["id"]                  = 0000,
		["type"]				= {"Special"},
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
        ["stats"] = {
            ["hp"]             = 500,
            ["crit"]		   = 25,
        },
        ["effects"] = {
        	["pass"]		= {   
        		["name"]		 = "Big Hands",
               	["unique"]		 = true,
                ["description"]  = "Gain {{sti|critical strike chance|{{pp|0 to 30|key=%|0 to 3000 by 100|type='''bonus''' health|color=hp|label=Crit chance}}}} {{as|critical strike chance}}.",
			},
        },
        ["recipe"]              = {"Giant's Belt", "Brawler's Gloves", "Brawler's Gloves"},
        ["buy"]                 = 2600,
    },
	["Awakened Soulstealer"] = {
		["id"]				= 2178,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 80,
			["hp"]				= 150,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Wandering Soul",
               	["unique"]		= true,
               	["description"]	= "Scoring a champion {{WRtip|takedown}} within 3 seconds of damaging them will {{sti|ah|reduce}} your abilities' remaining cooldowns by 25%. You also gain {{as|{{sti|ms|icononly=true}} 10% of their '''base''' move speed}} and {{as|{{sti|ah|icononly=true}} 50% of their ability haste}} until they respawn. This ability haste can stack.",
            },
		},
		["recipe"]			= {"Fiendish Codex", "Blasting Wand", "Ring of Revelation"},
		["buy"]				= 3000,
	},
	["Axiom Arc"] = {
		["id"]				= 0000,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ad"]				= 55,
			["ah"]				= 20,
			["armpenflat"]		= 18,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Flux",
               	["unique"]		= true,
               	["description"]	= "Scoring a champion {{WRtip|takedown}} within 3 seconds of damaging them refunds 15% {{as|(+ {{fd|2}}% per 10 Armor Pen)}} of your ultimate ability's '''total''' cooldown.",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Serrated Dirk"},
		["buy"]				= 3200,
	},
	["B. F. Sword"] = {
		["id"]				= 2224,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
		},
		["recipe"]			= {"Long Sword", "Long Sword"},
		["buy"]				= 1500,
	},
	["Bami's Cinder"] = {
		["id"]				= 2307,
		["tier"]			= 2,
		["itemlimit"]		= "Immolate",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 250,
			["ah"]              = 5,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Immolate",
               	["unique"]		= true,
               	["description"]	= "While in combat, deal {{pp|10 to 20 for 15}} {{as|magic damage}} per second to nearby enemies, increased to 115% against {{WRtip|minions}} and {{WRtip|monsters}}.",
            },
		},
		["recipe"]			= {"Ruby Crystal", "Ring of Revelation"},
		["buy"]				= 1200,
	},
	["Bandleglass Mirror"] = {
		["id"]				= 2189,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 20,
			["ah"]				= 10,
			["mp5"]				= 50,
		},
		["recipe"]			= {"Amplifying Tome", "Ring of Revelation"},
		["buy"]				= 900,
	},
	["Banshee's Veil"] = {
		["id"]				= 2162,
		["tier"]			= 3,
		["itemlimit"]		= "Annul",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= true,
		},
		["stats"]			= {
			["ap"]				= 105,
			["mr"]				= 40,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Annul",
               	["unique"]		= true,
               	["description"]	= "Grants a {{WRtip|spell shield}} that blocks the next enemy champion ability.",
				["cd"]			= "30",
            },
		},
		["recipe"]			= {"Verdant Barrier", "Blasting Wand"},
		["buy"]				= 3000,
	},
	["Berserker's Greaves"] = {
		["id"]				= 2403,
		["tier"]			= 2,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 35,
			["msflat"]			= 45,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Blessed Blade",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|heal}} for {{as|10|heal}} {{WRtip|on-hit}}.",
            },
		},

		["recipe"]			= {"Boots of Speed", "Dagger"},
		["buy"]				= 1200,
	},
	["Black Cleaver"] = {
		["id"]				= 2289,
		["tier"]			= 3,
		["itemlimit"]		= "Anti-armor",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["ah"]				= 20,
			["hp"]				= 400,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Sunder",
               	["unique"]		= true,
               	["description"]	= "Dealing {{as|physical damage}} to an enemy champion inflicts {{as|6% armor reduction|arpen}} for 6 seconds, refreshing on subsequent hits and stacking up to 5 times for {{as|30% reduction|arpen}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Chase",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|on-hit}} grant {{as|{{rd|20|10}} '''bonus''' move speed}} for 2 seconds. You also gain {{as|{{rd|40|20}} '''bonus''' move speed}} toward enemies with maximum stacks of {{sbc|Sunder}}.",
            },
		},
		["recipe"]			= {"Kindlegem", "Long Sword", "Phage"},
		["buy"]				= 3000,
	},
	["Black Mist Scythe"] = {
		["id"]				= 2164,	
		["tier"]			= 3,
		["itemlimit"]		= "Quest",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Sentry",
               	["unique"]		= true,
               	["description"]	= "You deal 2 '''bonus''' damage against {{WRi|Warding Totem}} revealed by {{WRi|Sweeping Lens}}, {{WRi|Control Ward}}, or {{ui|Scryer's Bloom}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Versatile",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|14 '''bonus''' attack damage}} or {{as|28 ability power}} (Adaptive).",
            },
        	["pass3"]			= {
        		["name"]		= "Soulcast",
               	["unique"]		= true,
               	["description"]	= "Generates a stack every 60 seconds, granting {{g|60|wr=true}}, {{as|25 '''bonus''' health}}, and {{as|2 '''bonus''' attack damage}} or {{as|4 ability power}} (Adaptive).",
               	["description2"]= "This stacks up to 10 times for {{g|750|wr=true}}, {{as|250 '''bonus''' health}}, and {{as|20 '''bonus''' attack damage}} or {{as|40 ability power}} (Adaptive).",
            },
        	["pass4"]			= {
        		["name"]		= "Tribute",
               	["unique"]		= true,
               	["description"]	= "The ally with the most ''Tribute'' stacks is deemed the ''Perfect Partner''. You gain {{as|10% '''bonus''' move speed}} out of combat while facing ''Perfect Partner'', increased to {{as|30%|ms}} while over 2500-range.",
            },
		},
        ["recipe"]              = {"Spectral Sickle"},
        ["buy"]                 = "=>Spectral Sickle",
	},
    ["Black Spear"] = {
        ["id"]                  = 0000,
        ["tier"]                = 1,
        ["type"]                = {"Starter"},
        ["champion"]            = {"Kalista"},
        ["limit"]               = "Limited to 1 '''Black Spear'''.",
        ["modes"] = {
			["classic_5v5"]	    = true,
			["aram_hextech"]	= true,
        },
        ["effects"] = {
            ["act"] = {
                ["name"]        = "Oathsworn Bond",
                ["unique"]      = true,
                ["description"] = "Consumes this item to initiate a {{fd|3.5}}-second [[cast time]] and a 3-second {{WRtip|channel}} afterwards from the user and the target allied champion, both becoming bound allies. The target is unable to act for 6 seconds after the channel's duration. Afterwards, the target becomes an ''Oathsworn''.",
            },
        },
    },
	["Blackfire Torch"] = {
		["id"]				= 2804,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 80,
			["ah"]				= 20,
			["mana"]			= 500,
		},
		["effects"]			= {
        	["pass"] = {   
                ["name"]         = "Baleful Blaze",
                ["unique"]       = true,
                ["description"]  = "Dealing [[ability damage]] burns enemies, causing them to take{{ft|{{as|10|mdamage}} {{as|(+1% AP)}} {{as|'''bonus''' magic damage}} every {{fd|0.5}} seconds over 3 seconds. {{as|'''bonus''' magic damage}} is increased to {{as|20|mdamage}} against monsters.|{{as|60|mdamage}} {{as|(+ 6% AP)}} {{as|'''total''' magic damage}} over 3 seconds, {{as|'''total''' magic damage}} is increased to {{as|120|mdamage}} against monsters.}}",
            },
            ["pass2"] = {   
                ["name"]        = "Blackfire",
                ["unique"]      = true,
                ["description"] = "For each champion, and epic monster afflicted with your ''Baleful Blaze'', increase your {{as|ability power}} by 4%.",
            },
		},
		["recipe"]			= {"Lost Chapter", "Fated Ashes"},
		["buy"]				= 2800,
	},
	["Blade of the Ruined King"] = {
		["id"]				= 2242,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["as"]				= 30,
			["lifesteal"]		= 12,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Ruined Strikes",
               	["unique"]		= true,
               	["description"]	= "Basic attacks deal {{as|'''bonus''' physical damage}} {{WRtip|on-hit}} equal to {{as|{{rd|8%|{{fd|6}}%}} target's '''current''' health}}, with a minimum of 15 against all units, and a maximum of 100 against {{WRtip|monsters}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Drain",
               	["unique"]		= true,
               	["description"]	= "Hitting a champion with 3 basic attacks or abilities within 2 seconds {{WRtip|slows}} the target by 30% for 1.5 seconds.",
				["cd"]			= "30",
            },
		},
		["recipe"]			= {"Pickaxe", "Vampiric Scepter", "Recurve Bow"},
		["buy"]				= 3100,
	},
	["Blasting Wand"] = {
		["id"]				= 2125,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 40,
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 800,
	},
	["Bloodthirster"] = {
		["id"]				= 2243,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 75,
			["lifesteal"]		= 15
			
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Ichorshield",
               	["unique"]		= true,
               	["description"]	= "Convert excess healing from your {{as|lifesteal}} to a {{WRtip|shield}} that absorbs up to {{pp|165 to 345 for 15}} damage",
            },
		},
		["recipe"]			= {"Vampiric Scepter", "B. F. Sword"},
		["buy"]				= 3200,
	},
    ["Bloodletter's Curse"] = {
        ["id"]                  = 2963,
        ["tier"]                = 3,
        ["itemlimit"]			= "Anti-magic resist",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
        ["stats"] = {
            ["ap"]              = 65,
            ["hp"]              = 350,
            ["ah"]              = 15,
        },
        ["effects"] = {
            ["pass"] = {   
                ["name"]        = "Vile Decay",
                ["unique"]      = true,
                ["description"] = "Dealing {{as|magic damage}} to an enemy champion with abilities applies a stack of Vile Decay to them for 6 seconds, stacking up to 4 times and up to once per basic attack or ability per {{WRtip|cast instance}} every {{fd|0.3}} seconds. Each stack inflicts {{as|{{fd|7.5}}% magic resistance}} reduction, up to {{as|30%|mr}} at 4 stacks.",
            },
        },
        ["recipe"]              = {"Haunting Guise", "Fiendish Codex"},
        ["buy"]                 = 2900,
    },
	["Boots of Dynamism"] = {
		["id"]				= 2410,
		["tier"]			= 1,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 15,
			["msflat"]			= 45,
			["armpenflat"]		= 10,
		},
		["recipe"]			= {"Boots of Speed"},
		["buy"]				= 1200,
	},
	["Boots of Mana"] = {
		["id"]				= 2409,
		["tier"]			= 2,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 25,
			["mp5"]				= 75,
			["msflat"]			= 45,
			["mpenflat"]		= 8,
		},
		["effects"]			= {
           	["pass"]			= {
        		["name"]		= "Big Bully",
               	["unique"]		= true,
               	["description"]	= "Your attacks and abilities deal {{as|18 '''bonus''' true damage}} against minions.",
            },
			["pass2"]			= {
        		["name"]		= "Equilibrium",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|+50% '''base''' health regeneration}} if you do not use {{sti|mana}}.",
            },
		},
		["recipe"]			= {"Boots of Speed", "Amplifying Tome"},
		["buy"]				= 1200,
	},
	["Boots of Speed"] = {
		["id"]				= 2601,
		["tier"]			= 1,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["msflat"] = 25,
		},
		["buy"]				= 400,
	},
	["Bramble Vest"] = {
		["id"]				= 2325,
		["tier"]			= 2,
		["itemlimit"]		= "Thorns",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 30,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Thorns",
               	["unique"]		= true,
               	["description"]	= "When struck by a basic attack, you deal {{as|4 {{as|(+ 6% '''bonus''' armor)}} magic damage|mdamage}} to the attacker and, if they are a {{WRtip|champion}}, inflict 40% {{WRtip|Grievous Wounds}} for 3 seconds.",
            },
		},
		["recipe"]			= {"Cloth Armor"},
		["buy"]				= 1000,
	},
	["Brawler's Gloves"] = {
		["id"]				= 1051,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["crit"]			= 10,
		},
		["buy"]				= 500,
	},
	["Bulwark of the Mountain"] = {
		["id"]				= 2165,	
		["tier"]			= 3,
		["itemlimit"]		= "Quest",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {	
			["ah"]				= 10,
			["hp"]				= 175,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Sentry",
               	["unique"]		= true,
               	["description"]	= "You deal 2 '''bonus''' damage against {{WRi|Warding Totem}} revealed by {{WRi|Sweeping Lens}}, {{WRi|Control Ward}}, or {{ui|Scryer's Bloom}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Soulcast",
               	["unique"]		= true,
               	["description"]	= "Generates a stack every 60 seconds, granting {{g|60|wr=true}}, {{as|25 '''bonus''' health}}, and {{as|2 '''bonus''' attack damage}} or {{as|4 ability power}} (Adaptive).",
               	["description2"]= "This stacks up to 10 times for {{g|750|wr=true}}, {{as|250 '''bonus''' health}}, and {{as|20 '''bonus''' attack damage}} or {{as|40 ability power}} (Adaptive).",
            },
        	["pass3"]			= {
        		["name"]		= "Tribute",
               	["unique"]		= true,
               	["description"]	= "The ally with the most ''Tribute'' stacks is deemed the ''Perfect Partner''. You gain {{as|10% '''bonus''' move speed}} out of combat while facing ''Perfect Partner'', increased to {{as|30%|ms}} while over 2500-range.",
            },
		},
        ["recipe"]              = {"Relic Shield"},
        ["buy"]                 = "=>Relic Shield",
	},
	["Catalyst of Aeons"] = {
		["id"]				= 2126,
		["tier"]			= 2,
		["itemlimit"]		= "Eternity",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["hp"]				= 200,
			["mana"]			= 300,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Eternity",
               	["unique"]		= true,
               	["description"]	= "You restore {{as|mana}} equal to 15% of incoming damage taken from champions, and {{as|{{sti|heal}}}} for {{as|20% of mana spent}}, up to {{as|15 health}} per cast. Toggled abilities can only heal for up to 15 per second.",
            },
		},
		["recipe"]			= {"Ruby Crystal"},
		["buy"]				= 1100,
	},
	["Caulfield's Warhammer"] = {
		["id"]				= 2207,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 25,
			["ah"]				= 10,
		},
		["recipe"]			= {"Long Sword" , "Long Sword"},
		["buy"]				= 1200,
	},
	["Chain Vest"] = {
		["id"]				= 2305,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["armor"]			= 40,
		},
		["recipe"]			= {"Cloth Armor"},
		["buy"]				= 900,
	},
    ["Chainlaced Crushers"] = {
		["id"]				= 2413,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= "=>Mercury's Treads",
			["msflat"]			= "=>Mercury's Treads",
			["mr"]				= 35,
			["tenacity"]		= "=>Mercury's Treads",
		},
		["effects"]			= {
           	["pass"]			= {
        		["name"]		= "Noxian Persistance",
               	["unique"]		= true,
               	["description"]	= "Taking {{as|magic damage}} from champions grants you a {{WRtip|shield}} that absorbs {{pp|20 to 140 for 15|color=mdamage}} {{as|(+ 5% '''maximum''' health)}} {{as|magic damage}} for 5 seconds.",
               	["cd"]			= "12"
            },
		},
		["recipe"]			= {"Mercury's Treads"},
		["buy"]				= 2200,
	},
	["Chempunk Chainsword"] = {
		["id"]				= 2252,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 45,
			["ah"]				= 15,
			["hp"]				= 400,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Punishment",
               	["unique"]		= true,
               	["description"]	= "Dealing {{as|physical damage}} to enemy champions inflicts 50% {{WRtip|Grievous Wounds}} for 3 seconds.",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Executioner's Calling"},
		["buy"]				= 2800,
	},
	["Cloth Armor"] = {
		["id"]				= 1029,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 20,
		},
		["buy"]				= 500,
	},
	["Control Ward"] = {
		--["id"]				= ,
		["type"]			= {"Trinket"},
		["limit"]			= "controlwarding, trinket",
		["effects"]			= {
        	["act"]			= {   
               	["description"]	= "Place a visible {{WRtip|Control Ward}} at the target location, which grants {{WRtip|sight}} over the surrounding 900-range and {{WRtip|true sight|reveals}} enemy {{WRtip|wards}}, {{WRtip|stealthed trap|stealthed traps}}, and {{WRtip|Camouflage|camouflaged}} {{WRtip|champions}}.",
               	["cd"]			= "100",
               	["range"]		= 500,
            },
        	["pass"]			= {
               	["unique"]		= true,
               	["description"]	= "After 11:00 elapse, the active cooldown is reduced by 10 seconds.",
            },
		},
	},
	["Cosmic Drive"] = {
		["id"]				= 2167,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 300,
			["ap"]				= 70,
			["ah"]              = 25,
			["ms"]				= 4,
		},
		["effects"]         = {
			["pass"]       = {
				["name"]		= "Spelldance",
               	["unique"]		= true,
               	["description"]	= "Dealing {{as|magic|magic damage}} or {{as|true|true damage}} damage to champions grants {{as|30 '''bonus''' move speed}}  for 4 seconds.",
			},
		},
		["recipe"]			= {"Aether Wisp", "Fiendish Codex", "Kindlegem"},
		["buy"]				= 3000,
	},
    ["Crimson Lucidity"] = {
		["id"]				= 2415,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["mp5"]				= 75,
			["msflat"]			= "=>Ionian Boots of Lucidity",
			["ah"]				= 25,
		},
		["effects"]			= {
           	["pass"]			= {
        		["name"]		= "Summoned",
               	["unique"]		= true,
               	["description"]	= "Reduces [[WR:spell|spell]] cooldowns by 20%.",
            },
           	["pass2"]			= {
        		["name"]		= "Noxian Haste",
               	["unique"]		= true,
                ["description"] = "{{WRtip|heal|Healing}}, {{WRtip|shield|shielding}} or buffing an ally, damaging abilities against champions, and using [[summoner spell]]s grants you {{as|{{rd|10%|8%}} '''bonus''' movement speed}} for 4 seconds. This can be triggered from the same {{WRtip|cast instance}} only once every 4 seconds.",
            },
		},
		["recipe"]			= {"Ionian Boots of Lucidity"},
		["buy"]				= 2000,
	},
	["Cryptbloom"] = {
		["id"]				= 2187,
		["tier"]			= 3,
		["itemlimit"]		= "Anti-magic resist",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 75,
			["mpen"]			= 30,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Life from Death",
               	["unique"]		= true,
               	["description"]	= "When a champion that you damaged within 3 seconds dies, a nova spread from their corpse that restores {{as|100|health}} {{as|(+ 20% AP)}} {{as|health|health}} to allies",
				["cd"]			= 60,
            },
		},
		["recipe"]			= {"Fiendish Codex", "Void Amethyst", "Amplifying Tome"},
		["buy"]				= 3000,
	},
	["Echoes of Helia"] = {
		["id"]				= 2188,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 40,
			["hp"]  			= 200,
			["mp5"]				= 50,
			["ah"]				= 20,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Soul Siphon",
               	["unique"]		= true,
               	["description"]	= "Gain 30% of {{tt|pre-mitigation damage|Damage calculated before modifiers}} dealt to champions as ''Soul Charges'', up to {{pplevel|80 to 250|extendtolevel=20}}. {{WRtip|Healing}} or {{WRtip|shielding}} an allied champion ''(excluding yourself)'' consumes all charges to heal them equal to the consumed amount",
            },
		},
		["recipe"]			= {"Bandleglass Mirror", "Kindlegem"},
		["buy"]				= 2400,
	},
    ["Endless Hunger"] = {
        ["id"]                  = 0000,
		["type"]				= {"Special"},
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
        ["stats"] = {
            ["ad"]             = 65,
            ["tenacity"]       = 20,
            ["omnivamp"]	   = 8,
        },
        ["effects"] = {
        	["pass"]				= {   
        		["name"]		= "Famine",
               	["unique"]		= true,
               	["description"] = "Gain {{as|5|ah}} {{as|(+20% '''bonus''' AD)}} {{as|ability haste}}.",
            },
            ["pass2"]				= {   
        		["name"]		= "Feast",
               	["unique"]		= true,
               	["description"] = "Scoring a {{WRtip|takedown}} against an enemy champion within 3 seconds of damaging them grants you {{as|15% omnivamp}} for 8 seconds.",
            },
        },
        ["recipe"]              = {"Vampiric Scepter", "B. F. Sword"},
        ["buy"]                 = 3200,
    },
	["Dagger"] = {
		["id"]				= 1042,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 12,
		},
		["buy"]				= 400,
	},
	["Dawncore"] = {
		["id"]				= 0000,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ap"]				= 60,
			["ah"]				= 15,
			["mana"]			= 400,
		},
		["effects"]			= {
        	["pass"] = {   
                ["name"]        = "First Light",
                ["unique"]      = true,
                ["description"] = "Gain {{as|0.7% heal and shield power|hsp}} and {{as|1 ability power}} per {{as|100 '''maximum''' mana}}.",
            },
		},
		["recipe"]			= {"Lost Chapter", "Lost Chapter"},
		["buy"]				= 2700,
	},
	["Dawnshroud"] = {
		["id"]				= 2361,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["armor"]			= 50,
			["hp"]				= 250,
			["mr"]				= 30
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Dawnbringer",
               	["unique"]		= true,
               	["description"]	= "If you are within {{WRtip|cr|icononly=true}} 400 units of an enemy champion when you {{WRtip|immobilize}} an enemy champion or are immobilized by enemy champions, you deal {{as|40 {{as|(+ {{fd|2.5}}% '''bonus''' health)}} magic damage|mdamage}} to nearby enemy champions and {{WRtip|true sight|reveal}} them for 3 seconds. For the same duration, you gain 20% '''bonus''' {{as|{{sti|armor}}}} and {{as|{{sti|magic resist}}}}.",
               	["cd"]			= "3",
            }
		},
		["recipe"]			= {"Spectre's Cowl", "Chain Vest"},
		["buy"]				= 2700,
	},
	["Dead Man's Plate"] = {
		["id"]				= 2346,
		["tier"]			= 3,
		["itemlimit"]		= "Momentum",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 70,
			["hp"]				= 350,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Momentum",
               	["unique"]		= true,
               	["description"]	= "Your movement generates stacks of {{WRb|Momentum}}, which is all expended by basic attacks and decays while movement is {{WRtip|impaired}}.",
               	["description2"]= "Each stack grants {{as|{{fd|0.4}} '''bonus''' move speed}}, stacking up to 100 times for {{as|40 '''bonus''' move speed}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Crushing Blow",
               	["unique"]		= true,
               	["description"]	= "Your basic attacks deal {{as|'''bonus''' magic damage}} equal to expended ''Momentum''. {{WRtip|Melee}} basic attacks that expend maximum ''Momentum'' also {{WRtip|slow}} by 75% for 1 second.",
            },
		},
		["recipe"]			= {"Chain Vest", "Winged Moonplate", "Ruby Crystal"},
		["buy"]				= 2800,
	},
	["Death's Dance"] = {
		["id"]				= 2257,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 50,
			["ah"]				= 15,
			["armor"]			= 45,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Cauterize",
               	["unique"]		= true,
               	["description"]	= "{{rd|30%|12%}} of {{as|physical|pdamage}} and {{as|magic|mdamage}} damage taken from champions is instead dealt as {{as|true damage}} over 3 seconds, dealing a portion of the stored damage every second.",
            },
        	["pass2"]			= {
        		["name"]		= "Defy",
               	["unique"]		= true,
               	["description"]	= "Champion {{WRtip|takedowns}} remove {{sbc|Cauterize's}} remaining stored damage and {{WRtip|heal}} you for {{as|90% '''bonus''' AD}} over 2 seconds.",
            },
		},
		["recipe"]			= {"Pickaxe", "Caulfield's Warhammer", "Chain Vest"},
		["buy"]				= 3300,
	},
    ["Diadem of Songs"] = {
        ["id"]                  = 2119,
        ["tier"]                = 4,
		["itemlimit"]		= "Tear of the Goddess",
		["menu"]			= "=>Whispering Circlet",
        ["stats"] = {
            ["hp"]              = "=>Whispering Circlet",
            ["hsp"]             = "=>Whispering Circlet",
            ["mana"]            = 1200,
            ["mp5"]             = "=>Whispering Circlet",
        },
        ["effects"] = {
            ["pass"] = {
                ["name"]        = "Harmony",
                ["unique"]      = true,
                ["description"] = "Grants {{as|heal and shield power}} equal to {{as|{{fd|0.25}}% '''maximum''' mana}}.  Refunds {{as|25% of mana spent}}.",
            },
            ["pass2"] = {
                ["name"]        = "Diadem",
                ["unique"]      = true,
                ["description"] = "While you or an ally you have {{as|Healed}} or {{as|shielded}} in the last 3 seconds is in combat with enemy champion, each second, {{as|heal}} the nearest and {{tt|most wounded|Lowest health percent}} allied champion within 800 units for {{as|{{fd|0.8}}% of your '''maximum''' mana}}.",
            },
        },
        ["recipe"]              = {"Whispering Circlet"},
        ["buy"]                 = "=>Whispering Circlet",
    },
	["Divine Sunderer"] = {
		["id"]				= 2272,
		["tier"]			= 3,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 25,
			["ah"]				= 25,
			["hp"]				= 425,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Spellblade",
               	["unique"]		= true,
               	["description"]	= "After using an ability, your next basic attack within 10 seconds deals {{as|'''bonus''' physical damage}} {{WRtip|on-hit}} equal to {{as|{{rd|10%|7%}} target's '''maximum''' health}}, with a minimum damage equal to {{as|125% '''base''' AD}} and a maximum damage against {{WRtip|monsters}} equal to {{as|225% '''base''' AD}}.",
               	["description2"]= "Against {{WRtip|champions|size=16px}}, you also {{as|{{sti|heal}}}} for {{as|{{rd|6%|{{fd|2.5}}%}} target's '''maximum''' health}}, with a minimum heal equal to {{as|{{rd|90%|50%}} '''base''' AD}}.",
               	["description3"]= "The damage is reduced by 50% against structures.",
				["cd"]			= "{{fd|1.5}} (post-effect)",
            },
		},
		["recipe"]			= {"Sheen", "Jaurim's Fist", "Kindlegem"},
		["buy"]				= 3330,
	},
	["Dusk and Dawn"] = {
		["id"]				= 2185,
		["tier"]			= 3,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 60,
			["as"]				= 20,
			["hp"]				= 300,
		},
		["effects"]			= {
            ["pass"] = {
                ["name"]        = "Spellblade",
                ["unique"]      = true,
                ["description"] = "After using an [[Champion ability|ability]], your next basic attack within 10 seconds deals {{as|75% '''base''' AD}} {{as|(+ 10% AP)}} {{as|'''bonus''' magic damage}} and {{WRtip|heals}} you for {{as|10% AP}} {{as|(+ 3% '''bonus''' health)}} on-hit, and applies {{WRtip|on-hit}} effects to the target again after a {{fd|0.2}}-second delay, starts after using the empowered attack).",
                ["description2"]= "The damage is reduced to 50% against structures.",
				["cd"]			= "{{fd|1.5}} (post-effect)",
            },
		},
		["recipe"]			= {"Blasting Wand", "Sheen", "Kindlegem"},
		["buy"]				= 3100,
	},
	["Duskblade of Draktharr"] = {
		["id"]				= 2256,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["ah"]				= 10,
			["armpenflat"]		= 18,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Nightstalker",
               	["unique"]		= true,
               	["description"]	= "Your next basic attack against an enemy champion deals {{as|{{pp|60 to 160 for 15}} '''bonus''' physical damage}} and {{WRtip|slow|slows}} by 99% for {{fd|0.35}} seconds.",
               	["description2"]= "Scoring a champion {{WRtip|takedown}} will {{sti|ah|reset}} the cooldown.",
				["cd"]			= "10",
            },
		},
		["recipe"]			= {"Serrated Dirk", "Caulfield's Warhammer"},
		["buy"]				= 3000,
	},
	["Eclipse"] = {
		["id"]				= 2286,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 60,
			["ah"]				= 20,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Ever Rising Moon",
               	["unique"]		= true,
               	["description"]	= "Hitting an enemy champion will inflict a stack for {{fd|1.8}} seconds, up to one per attack or cast per champion. Inflicting 2 stacks will consume them all to deal {{as|'''bonus''' physical damage}} equal to {{as|{{rd|6%|3%}} target's '''maximum''' health}} and grant you a {{WRtip|shield}} equal to {{rd|140|70}} {{as|(+ {{rd|35%|18%}} '''bonus''' AD)}} lasting 2 seconds.",
               	["description2"]= "Hits include damaging basic attacks, abilities, item effects, and spells, as well as inflicting crowd control and damage over time effects.",
				["cd"]			= "6",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Caulfield's Warhammer"},
		["buy"]				= 3000,
	},
    ["Edge of Durand"] = {
        ["id"]                  = 0000,
		["type"]			= {"Special"},
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
		},
        ["stats"] = {
            ["ad"]              = 25,
            ["crit"]            = 25,
            ["as"]				= 25,
        },
        ["effects"] = {
        	["pass"]				= {   
        		["name"]		= "Barrier Break",
               	["unique"]		= true,
               	["description"]	= "Your damaging attacks and abilities deal {{as|15|pdamage}} {{as|(+ 40% AD)}} {{as|'''bonus''' physical damage}} against {{WRtip|shield|shielded}} enemy champions; this damage is affected by critical strike modifiers. You also gain a {{WRtip|shield}} equal to 50% of the damage dealt lasting 3 seconds.",
            },
        },
        ["recipe"]              = {"Noonquiver"},
        ["buy"]                 = 3000,
    },
	["Edge of Night"] = {
		["id"]				= 2161,
		["tier"]			= 3,
		["itemlimit"]		= "Annul",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 50,
			["hp"]				= 250,
			["armpenflat"]		= 12,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Annul",
               	["unique"]		= true,
               	["description"]	= "Grants a {{WRtip|spell shield}} that blocks the next enemy ability.",
            },
		},
		["recipe"]			= {"Jaurim's Fist", "Long Sword", "Serrated Dirk",},
		["buy"]				= 3000,
	},
	["Essence Reaver"] = {
		["id"]				= 2267,
		["tier"]			= 3,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["crit"]			= 25,
			["ah"]				= 20
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Spellblade",
               	["unique"]		= true,
				["description"] = "Using an ability causes your next attack to deal {{as|135% '''base''' AD}} {{as|(+ {{pp|0 to 80|0 to 100 for 11|key1=%|label1=critical strike chance|showtype=false|formula=0.5 damage for every 1% critical strike chance}} based on critical strike chance)}} {{as|'''bonus''' physical damage}} and restores {{as|mana}} equal to{{ft|50% of that amount|{{as|{{ap|135*0.5}}% '''base''' AD}} {{as|(+ {{pp|0 to 25|0 to 100 for 11|key1=%|label1=critical strike chance|showtype=false|formula=0.25 mana restored for every 1% critical strike chance}} based on critical strike chance)}}}}.",
				["cd"]			= 1.5,
            },
		},
		["recipe"]			= {"Sheen", "Caulfield's Warhammer", "Brawler's Gloves"},
		["buy"]				= 3000,
	},
	["Executioner's Calling"] = {
		["id"]				= 2229,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 15,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Crippling Blow",
               	["unique"]		= true,
               	["description"]	= "{{as|Physical damage}} inflicts 40% {{WRtip|Grievous Wounds}} on enemy champions for 3 seconds.",
            },
		},
		["recipe"]			= {"Long Sword"},
		["buy"]				= 800,
	},
	["Experimental Hexplate"] = {
		["id"]				= 2806,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 35,
			["as"]				= 20,
			["hp"]				= 400,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Hexcharged",
               	["unique"]		= true,
               	["description"]	= "{{as|+20 ultimate haste}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Overdrive",
               	["unique"]		= true,
               	["description"]	= "Upon casting your ultimate ability, enter ''Overdrive'' to gain {{as|40% '''bonus''' attack speed}} and {{as|20% '''bonus''' move speed}} for 8 seconds.",
			["cd"]				= "{{tt|30|starts on-cast}}",
            },
		},
		["recipe"]			= {"Dagger", "Jaurim's Fist", "Phage"},
		["buy"]				= 3000,
	},
    ["Fated Ashes"] = {
        ["id"]                  = 2138,
        ["tier"]                = 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
        ["stats"] = {
            ["ap"]              = 40,
        },
        ["effects"] = {
            ["pass"] = {   
                ["name"]        = "Inflame",
                ["unique"]      = true,
                ["description"] = "Dealing ability damage burns enemies, causing them to take {{as|5| magic damage}} {{as|magic damage}} over 3 seconds. Deal an additional {{as|15| magic damage}} {{as|magic damage}} against monsters",
            },
        },
        ["recipe"]              = {"Amplifying Tome"},
        ["buy"]                 = 900,
    },
	["Fiendhunter Bolts"] = {
		["id"]				= 2239,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ms"]				= 4,
			["as"]				= 45,
			["crit"]			= 25,
		},
        ["effects"] = {
            ["pass"] = {   
                ["name"]        = "Night Vigil",
                ["unique"]      = true,
                ["description"] = "+20 {{as| ultimate haste}}.",
            },
            ["pass2"] = {   
                ["name"]        = "Opening Barrage",
                ["unique"]      = true,
                ["description"] = "After casting your ultimate ability, your next 3 basic attacks {{WRtip|on-attack}} within 8 seconds gain {{as|50% '''bonus''' attack speed}} and are empowered to {{WRtip|critically strike}} for{{ft|{{as|{{critical damage|wr=true|70|85}}|critical damage}} '''bonus''' damage.|{{sti|{{as|85% '''total''' critical damage}}}}.}}If an attack would have already critically struck, it instead critically strikes for{{ft|{{as|{{critical damage|wr=true|100|100}}|critical damage}} '''bonus''' damage|{{sti|{{as|100% '''total''' critical damage}}}}}}and deals {{as|'''bonus''' true damage}} equal to {{fd|17.5}}% of the triggering attack's damage {{tt|pre-mitigation|Damage calculated before modifiers}}.",
                ["cd"]          = 45
            },
        },
		["recipe"]			= {"Zeal", "Kircheis Shard"},
		["buy"]				= 2650,
	},
	["Fiendish Codex"] = {
		["id"]				= 2108,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["ap"]				= 25,
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 900,
	},
	["Fimbulwinter"] = {
		["id"]				= 2356,
		["tier"]			= 4,
		["itemlimit"]		= "Tear of the Goddess",
		["stats"]			= {
			["ah"]				= 15,
			["hp"]				= "=>Winter's Approach",
			["mana"]			= 1200,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|'''bonus''' health}} equal to {{as|10% '''maximum''' mana}}. Refunds {{as|15% of mana spent}}.",
            },
        	["pass2"]			= {
        	["name"]		= "Frozen Colossus",
               	["unique"]		= true,
               	["description"]	= "When you {{WRtip|Immobilize|Immobilize}} or {{WRtip|slow|slow}} an enemy champion, gain a {{WRtip|shield}} for ({{WRtip|melee|icononly=true|size=16px}} {{as|120}} {{as|(+ {{fd|4.5}}% '''maximum''' mana)}} \\ {{WRtip|ranged|icononly=true|size=16px}} {{as|60}} {{as|(+ {{fd|2.25%}} '''maximum''' mana)}}) lasting 3 seconds. The shield strength is increased to 180% if 2 or more enemy champions were nearby.",
               	["cd"]			= "8",
            },
		},
		["recipe"]			= {"Winter's Approach"},
		["buy"]				= "=>Winter's Approach",
	},
	["Forbidden Idol"] = {
		["id"]				= 2120,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["hsp"]				= 6,
			["mp5"]             = 25,
		},
		["buy"]				= 700,
	},
	["Force of Nature"] = {
		["id"]				= 2358,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 400,
			["mr"]				= 60,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {   
        	["name"]		= "Absorb",
               	["unique"]		= true,
               	["description"]	= "Taking ability damage will generate a stack of ''Steadfast'' lasting 7 seconds, which stacks up to 4 times. Subsequent hits and dealing damage against champions will refresh the stacks.",
               	["description2"]= "At maximum stacks, you gain {{as|6% '''bonus''' move speed}} and {{as|70 '''bonus''' magic resist}}.",
            },
		},
		["recipe"]			= {"Spectre's Cowl", "Winged Moonplate"},
		["buy"]				= 2750,
	},
	["Frozen Heart"] = {
		["id"]				= 2357,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["armor"]			= 80,
			["mana"]			= 200,
			["ah"]				= 25,
		},
		["effects"]			= {
        	["pass"]			= {
        	["name"]		= "Winter's Caress",
               	["unique"]		= true,
               	["description"]	= "Reduce {{as|attack speed|as}} of enemy {{WRtip|champions}} within 650 units by {{as|25%|as}}.",
            },
		},
		["recipe"]			= {"Warden's Mail", "Glacial Shroud"},
		["buy"]				= 2550,
	},
	["Galeforce"] = {
		["id"]				= 2296,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]			= 60,
			["crit"]			= 25,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["act"]				= {   
        		["name"]		= "Cloudburst",
               	["unique"]		= true,
               	["description"]	= "{{tip|Dash}} in the target direction (325-range), firing three missiles to the {{tt|most wounded|Lowest health percent}} enemy, prioritizing enemy champions (600-range).",
				["description2"]= "Each missile deals {{as|{{pp|40/3 to 125/3 for 15|round= 0}} {{as|(+ {{ap|35}}% '''bonus''' AD)}} physical damage|pdamage}}, for a total of {{as|{{pp|40 to 120 for 15}} {{as|(+ {{ap|35}}% '''bonus''' AD)}}|pdamage}}.",
				["cd"]			= "60",
            },
		},
		["recipe"]			= {"Pickaxe", "Noonquiver", "Long Sword"},
		["buy"]				= 3100,
	},
	["Gambler's Blade"] = {
		["id"]				= 0000,
		["tier"]			= 1,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["msflat"]			= 20,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Money in the Bank",
               	["unique"]		= true,
               	["description"]	= "Attacks and abilities that hit an enemy will generate {{pp|2 to 50 for 15|round= floor}} stacks. This effect can only trigger once every 6 seconds. When you kill an enemy champion, you consume all stacks to generate an equal amount of {{g|gold|wr=true}}. You lose 80% stacks upon death.",
            },
		},
		["buy"]				= 1700,
	},
	["Gargoyle Stoneplate"] = {
		["id"]				= 2383,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["armor"]			= 45,
			["mr"]				= 45,
			["hp"]				= 200,
		},
		["effects"]			= {
			["act"] = {
	    		["name"]		= "Stoneplate",
	           	["unique"]		= true,
	           	["description"]	= "Gain a {{WRtip|shield}} equal to {{as|100|health}} {{as|(+9% '''bonus''' health)|hp}} decaying over 2.5 seconds.",
				["cd"]			= "60",
			},
		},
		["recipe"]			= {"Chain Vest", "Negatron Cloak", "Ruby Crystal"},
		["buy"]				= 2900,
	},
	["Giant's Belt"] = {
		["id"]				= 2322,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["hp"]				= 300,
		},
		["recipe"]			= {"Ruby Crystal"},
		["buy"]				= 1000,
	},
	["Glacial Shroud"] = {
		["id"]				= 2128,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["armor"]			= 20,
			["mana"]			= 150,
		},
		["recipe"]			= {"Cloth Armor"},
		["buy"]				= 1000,
	},
	["Gluttonous Greaves"] = {
		["id"]				= 2408,
		["tier"]			= 2,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["msflat"]			= 45,
		},
		["effects"]			= {
			 ["pass"]			= {
        		["name"]		= "Balance of Power",
               	["unique"]		= true,
               	["description"]	= "{{as|+12 attack damage}} or {{as|+20 ability power}}.",
            },
        	["pass2"]		= {
        		["name"]		 = "Conversion",
               	["unique"]		 = true,
               	["description"]	 = "{{as|+5% omnivamp}}.",
               	["description2"] = "champion takedowns grant {{as|0.5% omnivamp}} up to {{as|5%|omnivamp}}.",
            },
		},
		["recipe"]			= {"Boots of Speed"},
		["buy"]				= 1000,
	},
	["Goredrinker"] = {
		["id"]				= 2293,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]		= 400,
			["ad"]	    = 45,
			["ah"]		= 15,
		},
		["effects"]			= {
			["pass"]			= {   
        		["name"]		= "Goredrink",
               	["unique"]		= true,
               	["description"]	= "{{as|+8% omnivamp}}."
            },
        	["act"]				= {   
        		["name"]		= "Thirsting Slash",
               	["unique"]		= true,
               	["description"]	= "Deal {{as|175% '''base''' AD}} {{as|physical damage}} to nearby enemies, {{WRtip|Heal|healing}} for {{as|20% AD}} {{as|(+ 10% '''missing''' health)}} for each {{WRtip|champion}} hit.",
				["cd"]			= "12",
				["range"]       = "400",
            },
		},
		["buy"]				= 3100,
		["recipe"]			= {"Phage", "Jaurim's Fist", "Ring of Revelation"},
	},
	["Guardian Angel"] = {
		["id"]				= 2259,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 45,
			["armor"]			= 40,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Resurrect",
               	["unique"]		= true,
               	["description"]	= "Upon taking lethal damage, you enter {{WRtip|resurrection}} for 4 seconds, undergoing {{WRtip|stasis}}.",
               	["description2"]= "Afterwards, you  {{as|{{sti|heal}}}} for {{as|50% '''base''' health}} and restore {{as|100% '''maximum''' mana}}.",
				["cd"]			= "180",
            },
		},
		["recipe"]			= {"B. F. Sword", "Chain Vest"},
		["buy"]				= 3200,
	},
    ["Gunmetal Greaves"] = {
		["id"]				= 2412,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 50,
			["msflat"]			= "=>Berserker's Greaves",
			["lifesteal"]		= 5,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Noxian Gait",
               	["unique"]		= true,
               	["description"]	= "Basic attacks against enemy {{WRtip|champions}} grant a decaying {{as|{{rd|10%|8%}} '''bonus''' movement speed}} over 2 seconds.",
            },
        	["pass2"]			= {   
        		["name"]		= "Blessed Blade",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|heal}} for {{as|12|heal}} {{WRtip|on-hit}}.",
            },
		},
		["recipe"]			= {"Berserker's Greaves"},
		["buy"]				= 2200,
	},
	["Guinsoo's Rageblade"] = {
		["id"]				= 2291,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 35,
			["ap"]				= 30,
			["as"]				= 30,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Wrath",
               	["unique"]		= true,
               	["description"]	= "Basic attacks deal {{as|30 '''bonus''' magic damage}} {{WRtip|on-hit}}.",
            },
            ["pass2"]			= {
        		["name"]		= "Seething Strike",
               	["unique"]		= true,
               	["description"]	= "Basic attacks grant 8% '''bonus''' attack speed for 3 seconds, stacking up to 32%. At maximum stacks, basic attacks {{WRtip|on-attack}} also generate a ''Phantom'' stack for 6 seconds, stacking up to 3 times upon which they are consumed {{WRtip|on-attack}} to trigger a ''Phantom Hit'' that applies {{WRtip|on-hit}} effects to the target after a {{fd|0.15}}-second delay.",
            },
		},
		["recipe"]			= {"Pickaxe", "Recurve Bow", "Amplifying Tome"},
		["buy"]				= 3000,
	},
	["Harmonic Echo"] = {
		["id"]				= 2155,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 40,
			["hp"]				= 200,
			["mp5"]             = 50,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Harmonic Echo",
               	["unique"]		= true,
                ["description"] = "{{WRtip|Heal|Healing}} or {{WRtip|shield|shielding}} an allied champion chains the effect to the other nearest and {{tt|most wounded|Lowest health percent}} allied champion within {{WRtip|cr|icononly=true}} 800 units of them (''excluding yourself''), granting them 30% of the heal or 35% of the shield's initial strength. If no other allied champions are in the radius, grant the same target an additional 30% of the heal or 35% of the shield.",
			},
		},
		["recipe"]			= {"Bandleglass Mirror", "Kindlegem"},
		["buy"]				= 2500,
	},
	["Haunting Guise"] = {
		["id"]				= 2123,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 30,
			["hp"]				= 100,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Madness",
               	["unique"]		= true,
               	["description"]	= "For each second in combat with enemy champions, deal 2% increased damage, stacking up to 3 times for a total of 6%.",
            },
		},
		["recipe"]			= {"Ruby Crystal", "Amplifying Tome"},
		["buy"]				= 1300,
	},
	["Hearthbound Axe"] = {
		["id"]				= 2210,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 20,
			["as"]				= 15,
		},
		["recipe"]			= {"Long Sword", "Dagger"},
		["buy"]				= 1200,
	},
	["Heartsteel"] = {
		["id"]				= 2366,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 25,
			["hp"]				= 700,
			["hp5"]				= 150,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Colossal Consumption",
               	["unique"]		= true,
                ["description"] = "Enemy champions within {{WRtip|cr|icononly=true}} 700 units will generate stacks over {{fd|2.5}} seconds, stacking up to 6 times.",
                ["description2"]= "Your next basic attack against a target with maximum stacks will consume them all to deal {{as|140|physical damage}} {{as|(+ {{fd|3.5}}% '''maximum''' health)}} {{as|'''bonus''' physical damage}} {{WRtip|on-hit}} and grant you permanent {{as|'''bonus''' health}} equal to{{ft|15% amount|{{as|{{ap|140*0.15}} (+ {{ap|3.5*0.15}}% '''maximum''' health)}}}} (20 second cooldown per target).",
            },
		},
		["recipe"]			= {"Giant's Belt", "Kindlegem", "Ruby Crystal"},
		["buy"]				= 2800,
	},
	["Hellfire Hatchet"] = {
		["id"]				= 0000,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ad"]				= 55,
			["ah"]				= 15,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Singe",
               	["unique"]		= true,
               	["description"]	= "{{as|+15% armor penetration}}.",
            },
            ["pass2"]			= {
        		["name"]		= "Char",
               	["unique"]		= true,
               	["description"]	= "Your damaging abilities and attacks heal you equal to {{as|{{fd|1.5}}% target's '''current''' Health}} and inflict a stack of ''Burn'' to them, dealing physical damage equal to {{as|1%|hp}} {{as|(|AD}}{{as|+ {{fd|0.4}}%|hp}} {{as|per 100 '''bonus''' Attack Damage)}} {{as|(|armor penetration}}{{as|+ 6%|hp}} {{as|per 100 armor penetration)}} {{as|target's '''maximum''' health}} over 2s.",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Serrated Dirk"},
		["buy"]				= 3000,
	},
	["Hexdrinker"] = {
		["id"]				= 2226,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 20,
			["mr"]				= 20,
		},
		["recipe"]			= {"Long Sword", "Null-Magic Mantle"},
		["buy"]				= 1200,
	},
	["Hextech Alternator"] = {
		["id"]				= 2160,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 45,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Revved",
               	["unique"]		= true,
               	["description"]	= "Your damaging abilities and {{as|empowered attacks}} against champions deal {{as|{{pp|25 to 60 for 15}} magic damage}}.",
				["cd"]			= 20,
            },
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 1100,
	},
	["Hextech Rocketbelt"] = {
		["id"]				= 2385,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 70,
			["hp"]				= 300,
		},
		["effects"]			= {
        	["act"]				= {   
        		["name"]		= "Protobelt",
               	["unique"]		= true,
               	["description"]	= "{{WRtip|Dash}} forward and unleash a cone of missiles that deals {{as|100|mdamage}} {{as|(+15% ap)|ap)}} {{as| magic damage}} (1075-range).",
				["description2"]= "Subsequent missiles deal 10% damage against the same {{WRtip|champion}} or {{WRtip|monster}}.",
				["cd"]			= "30",
				["range"]        = "325",
            },

		},
		["recipe"]			= {"Hextech Alternator", "Kindlegem", "Amplifying Tome"},
		["buy"]				= 2650,
	},
	["Hexoptics C44"] = {
		["id"]				= 2237,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["crit"]			= 25,
		},
		["effects"]			= {
            ["pass"] = {
                ["name"]        = "Magnification",
                ["unique"]      = true,
                ["description"] = "Deal {{pp|0 to 10 for 11|0 to 500|key=%|type=distance to target|formula=1% per 50 units away, up to a maximum of 10%.}} increased {{WRtip|basic damage}}. The distance is calculated from the {{WRtip|er|icononly=true}} edge of your current position to edge of the target's position at the time they are damaged.",
            },
            ["pass2"] = {
                ["name"]        = "Arcane Aim",
                ["unique"]      = true,
                ["description"] = "Scoring a {{WRtip|takedown}} against an enemy champion within 3 seconds of damaging them grants you {{sti|100 '''bonus''' attack range}} for 8 seconds.",
            },
        },
		["recipe"]			= {"Pickaxe", "Noonquiver", "Long Sword"},
		["buy"]				= 2900,
	},
	["Hollow Radiance"] = {
		["id"]				= 2183,
		["tier"]			= 3,
		["itemlimit"]		= "Immolate",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["hp"]				= 400,
			["mr"]				= 40,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Immolate",
               	["unique"]		= true,
               	["description"]	= "While in combat, deal {{pp|20 to 30 for 15}} {{as|(+ 1% '''bonus''' health)}} magic damage every second to nearby enemies, increased to 130% against {{WRtip|monsters}} and 200% against {{WRtip|minions}}.",
               	["range"]		= 325,
            },
        	["pass2"]			= {
        		["name"]		= "Desolate",
               	["unique"]		= true,
               	["description"]	= "Killing an enemy will cause them to explode dealing 30 {{as|(+ 2% '''bonus''' health)}} magic damage to nearby enemies.",
               	["range"]		= 350,
            },
		},
		["recipe"]			= {"Bami's Cinder", "Negatron Cloak"},
		["buy"]				= 2800,
	},
	["Horizon Focus"] = {
		["id"]				= 2172,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 25,
			["ap"]				= 80,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Hypershot",
               	["unique"]		= true,
               	["description"]	= "Your ability damage against champions will inflict them with ''Hypershot'' if it was cast from at least {{WRtip|cr|icononly=true}} 600 units away. The target is {{WRtip|standard sight|revealed}} and you deal 10% increased damage against them for 8 seconds.",
            },
        	["pass2"]			= {   
        		["name"]		= "Focus",
               	["unique"]		= true,
               	["description"]	= "Inflicting ''Hypershot'' will {{WRtip|standard sight|reveal}} surrounding enemy champions within {{WRtip|cr|icononly=true}} 1200 units for 3 seconds.",
				["cd"]			= 12,
            },
		},
		["recipe"]			= {"Fiendish Codex", "Fiendish Codex", "Amplifying Tome"},
		["buy"]				= 2700,
	},
	["Hubris"] = {
		["id"]				= 0000,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ad"]				= 65,
			["ah"]				= 15,
			["armpenflat"]		= 18,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Eminence",
               	["unique"]		= true,
               	["description"]	= "Scoring a champion {{WRtip|takedown}} within 3 seconds of damaging them will generate a permanent {{as|stack|buzzword3}} and grants you {{as|10 (+ 2 {{as|per stack|buzzword3}}) '''bonus''' attack damage}} for 70 seconds.",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Serrated Dirk", "Serrated Dirk"},
		["buy"]				= 3888,
	},
	["Hullbreaker"] = {
		["id"]				= 2375,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
		},
		["stats"]			= {
			["ad"]				= 50,
			["hp"]				= 400,
			["ms"]				= 5,
		},
		["effects"]			= {
			["pass"]			= {
        		["name"]		= "Skipper",
               	["unique"]		= true,
               	["description"]	= "Basic attacks against a certain target will generate a stack up to 4 times, upon which they are all consumed to deal {{as|'''bonus''' physical damage}}, reduced to 40% on {{WRtip|ranged}} users.",
				["description2"]= "<li>{{WRtip|Champions}} or epic {{WRtip|monsters}}: {{as|160% '''base''' AD}} {{as|(+ 5% '''maximum''' health)}}.</li><li>{{WRtip|Turrets}}: {{as|240% '''base''' AD}} {{as|(+ 9% '''maximum''' health)}}.</li>",
            },
        	["pass2"]			= {
        		["name"]		= "Boarding Party",
               	["unique"]		= true,
               	["description"] = "Nearby allied {{ui|Blue Siege Minion|siege}} and {{ui|Blue Super Minion|super}} minions gain {{as|{{sti|AR|icononly=true}} {{pp|20 to 130 for 15}} AR}} and {{as|{{sti|MR|icononly=true}} {{pp|10 to 120 for 15}} MR}}, reduced to{{ft|25% of that amount|{{as|{{pp|20 to 130 for 15}} AR}} and {{as|{{pp|10 to 120 for 15}} MR}}}}on {{WRtip|ranged}} users.",
            },
		},
		["recipe"]			= {"Jaurim's Fist",  "Jaurim's Fist"},
		["buy"]				= 3100,
	},
	["Iceborn Gauntlet"] = {
		["id"]				= 2150,
		["tier"]			= 3,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 30,
			["armor"]			= 50,
			["hp"]				= 250,
			["mana"]			= 250,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Spellblade",
               	["unique"]		= true,
               	["description"]	= "After using an ability, your next basic attack within 10 seconds deals {{as|'''bonus''' physical damage}} {{WRtip|on-hit}} equal to {{as|100% '''base''' AD}} {{as|(+ 25% '''bonus''' armor)}}, and the {{as|same damage}} to surrounding enemies within {{WRtip|cr|icononly=true}} 180 range. It also creates a {{tt|180 {{as|(+ 55% '''bonus''' armor)}}|Needs to be verified}} radius frost field under them for 2 seconds, which {{WRtip|slow|slows}} enemies within by 30%.",
               	["description2"]= "The damage is reduced by 50% against structures.",
				["cd"]			= "{{fd|1.5}} (post effect)",
            },
		},
		["recipe"]			= {"Glacial Shroud", "Kindlegem", "Sheen"},
		["buy"]				= 3100,
	},
	["Immortal Shieldbow"] = {
		["id"]				= 2279,
		["tier"]			= 3,
		["itemlimit"]		= "Lifeline",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["crit"]			= 25,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Lifeline",
               	["unique"]		= true,
               	["description"]	= [[If you take damage that would reduce you {{as|below 35% '''maximum''' health}}, you first gain a {{WRtip|shield}} for {{rd|350 to 650 for 15|300 to 550 for 15|pp=true}} lasting 3 seconds.]],
				["cd"]			= "70",
            },
		},
		["recipe"]			= {"Brawler's Gloves", "Long Sword", "Noonquiver"},
		["buy"]				= 3000,
	},
   ["Immortal Treads"] = {
		["id"]				= 2416,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["msflat"]			= "=>Gluttonous Greaves",
		},
		["effects"]			= {
           	["pass"]			= "=>Gluttonous Greaves",
           	["pass2"]			= "=>Gluttonous Greaves",
           	["pass3"]			= {
        		["name"]		= "Now and Forever",
               	["unique"]		= true,
                ["description"] = "While above {{as|50% of your '''maximum''' health}}, you deal 5% increased damage. While below {{as|50% of your '''maximum''' health}}, you gain 12% increased {{WRtip|heal|healing}} and {{WRtip|shield|shielding}}.",                
            },
		},
		["recipe"]			= {"Gluttonous Greaves"},
		["buy"]				= 2000,
	},
	["Imperial Mandate"] = {
		["id"]				= 2163,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 15,
			["ap"]				= 60,
			["mp5"]				= 50,
		},
		["effects"]			= {
			["pass"]			= {
        		["name"]		= "Control",
               	["unique"]		= true,
               	["description"]	= "your {{WRtip|crowd control}} abilities gain {{as|20 ability haste}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Command",
               	["unique"]		= true,
               	["description"]	= "Abilities that {{WRtip|immobilize}} an enemy champion mark them for 4 seconds. causing them to take 7% increased damage",
            },
		},
		["recipe"]			= {"Bandleglass Mirror", "Blasting Wand"},
		["buy"]				= 2600,
	},
	["Infinity Edge"] = {
		["id"]				= 2245,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 75,
			["crit"]			= 25,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Infinity",
               	["unique"]		= true,
               	["description"]	= "{{as|+30% critical strike damage|critical damage}}.",
            },
		},
		["recipe"]			= {"Pickaxe", "B. F. Sword", "Brawler's Gloves"},
		["buy"]				= 3400,
	},
	["Infinity Orb"] = {
		["id"]				= 2158,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 110,
			["mpenflat"]		= 15,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Inevitable Demise",
               	["unique"]		= true,
               	["description"]	= "Abilities and {{as|empowered|buzzword}} attacks will {{WRtip|critically strike}} for {{as|20% '''bonus''' damage|critical damage}} against enemies {{as|below 40% health}}.",
            }
		},
		["recipe"]			= {"Hextech Alternator", "Needlessly Large Rod"},
		["buy"]				= 3100,
	},
	["Ionian Boots of Lucidity"] = {
		["id"]				= 2407,
		["tier"]			= 2,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["mp5"]				= 50,
			["msflat"]			= 45,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Summoned",
               	["unique"]		= true,
               	["description"]	= "Reduces [[WR:spell|spell]] cooldowns by 15%.",
            },
		},
		["recipe"]			= {"Boots of Speed", "Ring of Revelation"},
		["buy"]				= 1000,
	},
	["Jaurim's Fist"] = {
		["id"]				= 2326,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 15,
			["hp"]				= 200,
		},
		["recipe"]			= {"Long Sword", "Ruby Crystal"},
		["buy"]				= 1200,
	},
	["Kaenic Rookern"] = {
		["id"]				= 2373,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp5"]				= 100,
			["hp"]				= 350,
			["mr"]				= 75,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Magebane",
               	["unique"]		= true,
               	["description"]	= "After 12 seconds without taking {{as|magic damage}}, you gain a {{WRtip|shield|icononly=true}} {{as|magic damage}} shield equal to {{pp|70 to 180 for 15}} {{as|(+ 10% '''maximum''' health)}} lasting until destroyed.",
            },
		},
		["recipe"]			= {"Negatron Cloak", "Spectre's Cowl"},
		["buy"]				= 2800,
	},
	["Kindlegem"] = {
		["id"]				= 2306,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["hp"]				= 175,
		},
		["recipe"]			= {"Ruby Crystal"},
		["buy"]				= 1000,
	},
	["Kircheis Shard"] = {
		["id"]				= 2231,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 20,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Jolt",
               	["unique"]		= true,
               	["description"]	= "deal {{as|40 '''bonus''' magic damage}} to enemy champions. attacks reduce Jolt cooldown by 1 second.",
               	["cd"]          = 25,
            },
		},
		["recipe"]			= {"Dagger"},
		["buy"]				= 800,
	},
	["Knight's Vow"] = {
		["id"]				= 2379,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["armor"]			= 40,
			["hp"]				= 200,
			["hp5"]				= 100,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Pledge",
               	["unique"]		= true,
               	["description"]	= "Upon purchase, you can elect an ally champion deemed ''Worthy'', forming a {{WRtip|tether}} between you and them. Champions can be under one ''Pledge'' at a time.",
            },
        	["pass2"]			= {
        		["name"]		= "Sacrifice",
               	["unique"]		= true,
               	["description"]	= "While the ''Worthy'' is tethered to you and you are {{as|above 30% health}}, redirect 12% of the {{tt|pre-mitigation|Damage calculated before the Worthy ally's modifiers}} {{as|physical|pdamage}} and {{as|magic|mdamage}} damage they take to you as the respective damage type. Additionally, you {{WRtip|heal}} for 10% of the {{tt|post-mitigation damage|Damage calculated after modifiers}} dealt by the ''Worthy'' against champions.",
               	["range"]		= 1200,
            },
		},
		["recipe"]			= {"Chain Vest", "Kindlegem"},
		["buy"]				= 2450,
	},
	["Last Whisper"] = {
		["id"]				= 2225,
		["tier"]			= 2,
		["itemlimit"]		= "Anti-armor",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"] = {
            ["ad"]              = 15,
            ["armpen"]          = 15,
        },
        ["recipe"]              = {"Long Sword"},
		["buy"]				= 1200,
	},
    ["Lord Dominik's Regards"] = {
        ["id"]                  = 2278,
        ["tier"]                = 3,
        ["itemlimit"]           = "Anti-armor",
        ["menu"] = {
            ["physical"]        = true,
            ["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
        },
        ["stats"] = {
            ["ad"]              = 35,
            ["crit"]            = 25,
            ["armpen"]          = 35,
        },
        ["effects"] = {
            ["pass"] = {   
                ["name"]        = "Giant Slayer",
                ["unique"]      = true,
                ["description"] = "Deal {{pp|0 to 12 for 13|0 to 1500|key=%|type=target's '''bonus''' health|formula=1% per 125 bonus health, up to a maximum of 12% at 1500 bonus health.|color=health}} increased damage against enemy champions."
            },
        },
        ["recipe"]              = {"Noonquiver", "Last Whisper",},
        ["buy"]                 = 3300,
    },
	["Kraken Slayer"] = {
		["id"]				= 2292,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 45,
			["as"]				= 35,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Bring it Down",
               	["unique"]		= true,
               	["description"]	= "Basic attacks on-hit grant a stack for 3 seconds, stacking up to 3 times upon which they are consumed to deal {{as|{{rd|150 to 210 for 15|120 to 168 for 15|pp=true}} '''bonus''' physical damage}} {{WRtip|on-hit}}, increased by {{pp|0 to 75|0 to 75 by 10|key=%|color=health|type=target's '''missing''' health|key1=%}}, for up to {{as|{{rd|150*1.7 to 210*1.7 for 15|120*1.7 to 168*1.7 for 15|pp=true}} '''bonus''' physical damage}}.",
            },
		},
		["recipe"]			= {"Hearthbound Axe", "Recurve Bow", "Long Sword"},
		["buy"]				= 2900,
	},
	["Liandry's Torment"] = {
		["id"]				= 2141,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 60,
			["hp"]				= 300,

		},
		["effects"]			= {
        	["pass"]			= {
        	["name"]		= "Torment",
               	["unique"]		= true,
               	["description"]	= "Ability damage and empowered attacks inflict a burn dealing {{as|magic damage}} equal to {{as|2% of target's '''maximum''' health}} over 3 seconds.",
            },
            ["pass2"]			= {
        	["name"]		= "Madness",
               	["unique"]		= true,
               	["description"]	= "Deal 2% more damage for each second in combat against enemy champions, capped at 6% after 3 seconds.",
            }
		},
		["recipe"]			= {"Fated Ashes", "Haunting Guise"},
		["buy"]				= 3000,
	},
	["Lich Bane"] = {
		["id"]				= 2143,
		["tier"]			= 3,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 10,
			["ap"]				= 100,
			["ms"]				= 6,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Spellblade",
               	["unique"]		= true,
               	["description"]	= "After using an ability, your next basic attack within 10 seconds deals {{as|'''bonus''' magic damage}} {{WRtip|on-hit}} equal to {{as|75% '''base''' AD}} {{as|(+ 50% AP)}}.",
               	["description2"]= "The damage is reduced to 50% against structures.",
				["cd"]			= "{{fd|1.5}} (post-effect)",
            },
		},
		["recipe"]			= {"Aether Wisp", "Amplifying Tome", "Sheen"},
		["buy"]				= 2800,
	},
	["Locket of the Iron Solari"] = {
		["id"]				= 2380,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["armor"]			= 30,
			["mr"]				= 30,
			["hp"]				= 300,
		},
		["effects"]			= {
        	["act"]				= {
        		["name"]		= "Locket",
               	["unique"]		= true,
               	["description"]	= "{{WRtip|shield}} yourself and nearby allied champions for {{pp|250 to 370 for 15|round=ceil|label1= target's level}} lasting {{fd|2.5}} seconds (1000-range).",
               	["description2"]= "This effect is reduced to 50% strength if the target has been affected by another {{sbc|Locket}} within 20 seconds.",
				["cd"]			= "60",
			},
		},
		["recipe"]			= {"Kindlegem", "Cloth Armor", "Null-Magic Mantle"},
		["buy"]				= 2500,
	},
	["Long Sword"] = {
		["id"]				= 2201,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 12,
		},
		["buy"]				= 500,
	},
	["Lost Chapter"] = {
		["id"]				= 2127,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 35,
			["mana"]			= 200,
			["ah"]				= 10,
		},
			["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Enlighten",
               	["unique"]		= true,
               	["description"]	= "Leveling up restores {{as|20%|mana}} max mana over 3 seconds",
            },
		},
		["recipe"]			= {"Amplifying Tome", "Ring of Revelation"},
		["buy"]				= 1200,
	},
	["Luden's Echo"] = {
		["id"]				= 2148,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 10,
			["ap"]				= 100,
			["mana"]			= 500,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Echo",
               	["unique"]		= true,
               	["description"]	= "your next damaging ability or {{as|empowered attacks|buzzword}} deal {{as|80|magic damage}} {{as|(+ 9% AP)}} {{as|magic damage}} to the primary target and up to 4 surrounding enemies.",
               	["description2"] = "For each secondary target fewer than the maximum it hits, deal another {{as|{{fd|22.2}}|magic damage}} {{as|(+ 1.4% AP)}} {{as|magic damage}} to the primary target.",
               	["cd"]			= "{{fd|9}}",
            },
		},
		["recipe"]			= {"Lost Chapter", "Hextech Alternator"},
		["buy"]				= 2800,
	},
	["Malignance"] = {
		["id"]				= 2180,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["ap"]				= 90,
			["mana"]			= 500,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Scorn",
               	["unique"]		= true,
               	["description"]	= "{{as|+20 ultimate haste}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Hatefog",
               	["unique"]		= true,
                ["description"] = "Your ultimate ability damage against champions will scorch the ground beneath them for 3 seconds, inflicting a burn to enemies within that deals{{ft|{{as|{{ap|60*3}}|magic damage}} {{as|(+ {{ap|5*3}}% AP)}} {{as|'''total''' magic damage}} over the duration|{{as|{{ap|60/4}}|magic damage}} {{as|(+ {{ap|5/4}}% AP)}} {{as|magic damage}} every {{fd|0.25}} seconds}} and reduces their {{as|magic resistance by 10}}.",
                ["cd"]          = "3 (per target, starts on zone creation)",
            },
		},
		["recipe"]			= {"Lost Chapter", "Blasting Wand"},
		["buy"]				= 2700,
	},
	["Manamune"] = {
		["id"]				= 2262,
		["tier"]			= 3,
		["type"]			= "=>Muramana",
		["itemlimit"]		= "Tear of the Goddess",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["ah"]				= 15,
			["mana"]			= 500,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|'''bonus''' attack damage}} equal to {{as|{{fd|1.5}}% '''maximum''' mana}}. Refunds {{as|15% of mana spent}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Mana Charge",
               	["unique"]		= true,
               	["description"]	= "Generates a charge every {{fd|3.3}} seconds, stacking up to 3 charges. Each basic attack {{WRtip|on-hit}} or mana expenditure consumes a charge and grants {{as|+20 mana}}, stacking up to {{as|700 mana}}.",
            },
        	["pass3"]			= {
               	["description"]	= "Transforms into {{WRi|Muramana}} at {{as|+700 mana}}.",
            },
		},
		["recipe"]			= {"Tear of the Goddess", "Caulfield's Warhammer"},
		["buy"]				= 2700,
	},
	["Mantle of the Twelfth Hour"] = {
		["id"]				= 2363,
		["tier"]			= 3,
		["itemlimit"]		= "Lifeline",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 600,
			["ah"]				= 20,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Lifeline",
               	["unique"]		= true,
               	["description"]	= "Upon taking damage that would reduce you {{as|below 30% '''maximum''' health}}, you gain {{as|'''base''' health}} equal to {{as| {{pp|200 to 300 for 15}} '''bonus''' health}} over 5 seconds, as well as {{WRtip|tenacity|20% tenacity}} and {{as|10% '''bonus''' move speed}}.",
               	["description2"] = "Over the same duration, restore {{as|health}} equal to {{as|{{pp|200 to 400 for 15}}|hp}} {{as|(+120% '''bonus''' armor)|armor}} {{as|(+120% '''bonus''' magic resist)|mr}} {{as|(+15% '''maximum''' health)|hp}}.",
				["cd"]			= "70",
            },
		},
		["recipe"]			= {"Kindlegem", "Giant's Belt"},
		["buy"]				= 2550,
	},
	["Maw of Malmortius"] = {
		["id"]				= 2246,
		["tier"]			= 3,
		["itemlimit"]		= "Lifeline",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["ah"]				= 10,
			["mr"]				= 45,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Lifeline",
               	["unique"]		= true,
               	["description"]	= "If you would take magic damage that would reduce you {{as|below 35% health}}, you first gain a {{WRtip|shield}} that absorbs {{as|{{pp|220 to 530 for 15}} magic damage}} for 3 seconds. You also gain {{as|{{sti|10% omnivamp}}}} until the end of combat.",
               	["cd"]			= 70,
            },
		},
		["recipe"]			= {"Hexdrinker", "Hexdrinker"},
		["buy"]				= 3000,
	},
	["Mejai's Soulstealer"] = {
		["id"]				= 2171,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 25,
			["hp"]				= 70,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Glory",
               	["unique"]		= true,
               	["description"]	= "Generate {{rd|3|4}} stacks for each champion kill and 2 stacks for each assist, stacking up to 30. Lose 10 stacks on death.",
            },
        	["pass2"]			= {
        		["name"]		= "Fear",
               	["unique"]		= true,
               	["description"]	= "For each stack of ''Glory'' you gain {{as|5 ability power}}, up to {{as|150|AP}}. You also gain {{as|10% '''bonus''' move speed}} while you have at least 10 stacks.",
            },
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 1800,
	},
	["Mikael's Blessing"] = {
		["id"]				= 2381,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 15,
			["hp"]				= 300,
			["mp5"]				= 50,
			["hsp"]				= 9,
		},
		["effects"]			= {
            ["act"] = {   
                ["name"]        = "Purify",
                ["unique"]      = true,
                ["description"] = "Remove all {{WRtip|crowd control}} debuffs (except {{WRtip|Airborne}} and {{WRtip|Suppression}}) from the target allied champion and {{tip|heal}} the target for {{pp|150 to 250 for 15|label1= target's level|color=heal}}.",
                ["cd"]          = "75",
            },
        },
		["recipe"]			= {"Forbidden Idol", "Kindlegem"},
		["buy"]				= 2500,
	},
	["Mercurial Scimitar"] = {
		["id"]				= 2297,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 45,
			["mr"]				= 30,
			["lifesteal"]		= 12,
		},
		["effects"]			= {
        	["act"]				= {   
        		["name"]		= "Quicksilver",
               	["unique"]		= true,
               	["description"]	= "{{WRtip|Cleanse}} all {{WRtip|crowd control}} (except {{WRtip|Airborne}}) effects, and gain {{WRtip|Cc-immunity}} for {{fd|0.25}} seconds.",
				["cd"]			= "60",
            },
        	["pass"]			= {   
        		["name"]			= "Perseverance",
               	["unique"]			= true,
               	["description"]		= "After {{Sbc|Quicksilver}} ends, gain {{sti|Tenacity|30% Tenacity}} and {{sti|slow resist|30% slow resist}} for {{fd|1.5}} seconds.",
            },

		},
		["recipe"]			= {"Quicksilver Sash", "Vampiric Scepter", "Long Sword"},
		["buy"]				= 3100,
	},
	["Mercury's Treads"] = {
		["id"]				= 2405,
		["tier"]			= 2,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 150,
			["tenacity"]		= 30,
			["mr"]				= 25,
			["msflat"]			= 45,
		},
		["recipe"]			= {"Boots of Speed", "Ruby Crystal"},
		["buy"]				= 1200,
	},
    ["Mogul's Mail"] = {
        ["id"]                  = 0000,
		["type"]				= {"Special"},
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
        ["stats"] = {
            ["hp"]             = 400,
            ["hp5"]     	   = 100,
            ["armor"]		   = 40,
        },
        ["effects"] = {
        	["pass"]		= {   
        		["name"]		 = "Deposit",
               	["unique"]		 = true,
				["description"]  = "Store {{pp|3 to 8|1 to 10 for 6|key1=%|label1=health lost per hit|formula=3 gold at 1% health lost per hit, 1 gold for every 1.8% (estimated)}} {{g|gold|wr=true}} when taking damage from enemy {{WRtip|champions}} or {{WRtip|turrets}}.",
				["cd"]			 = "1",
			},
            ["pass2"]		= {   
        		["name"]		= "Withdraw",
               	["unique"]		= true,
               	["description"] = "After being out-of-combat for 5 seconds, gain 500% of the {{g|gold|wr=true}} Stored from ''Deposit''.",
            },
            ["pass3"]		= {   
        		["name"]		= "Dividends",
               	["unique"]		= true,
               	["description"] = "Gain {{as|'''maximum''' health}} equal to 120% of the total {{g|gold|wr=true}} gained from ''Withdraw''.",
            },
        },
        ["recipe"]              = {"Giant's Belt", "Chain Vest"},
        ["buy"]                 = 2500,
    },
	["Morellonomicon"] = {
		["id"]				= 2149,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 15,
			["ap"]				= 75,
			["hp"]				= 300,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Affliction",
               	["unique"]		= true,
               	["description"]	= "Dealing {{as|magic damage}} to enemy champions inflicts 50% {{WRtip|Grievous Wounds}} for 3 seconds.",
            },
		},
		["recipe"]			= {"Oblivion Orb", "Kindlegem", "Amplifying Tome"},
		["buy"]				= 2550,
	},
	["Mortal Reminder"] = {
		["id"]				= 2249,
		["tier"]			= 3,
		["itemlimit"]		= "Anti-armor",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 35,
			["crit"]			= 25,
			["armpen"]			= 30,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Sepsis",
               	["unique"]		= true,
               	["description"]	= "Dealing {{as|physical damage}} to enemy champions inflicts 50% {{WRtip|Grievous Wounds}} for 3 seconds.",
            },
		},
		["recipe"]			= {"Last Whisper", "Executioner's Calling", "Brawler's Gloves"},
		["buy"]				= 3000,
	},
	["Muramana"] = {
		["id"]				= 2263,
		["tier"]			= 4,
		["itemlimit"]		= "Tear of the Goddess",
		["menu"]			= "=>Manamune",
		["stats"]			= {
			["ad"]				= "=>Manamune",
			["ah"]				= "=>Manamune",
			["mana"]			= 1200,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|'''bonus''' attack damage}} equal to {{as|2% '''maximum''' mana}}. Refunds {{as|15% of mana spent}}.",
            },
        	["pass2"]			= {   
        		["name"]		= "Shock",
               	["unique"]		= true,
               	["description"]	= "Your basic attacks against champions deal {{as|'''bonus''' physical damage}} equal to {{as|{{fd|1.5}}% of '''maximum''' mana}} and consume the same mana. Your ability damage against champions deal {{as|'''bonus''' physical damage}} equal to {{as|3.5% of '''maximum''' mana}} and consume the same mana. This effect occurs once per instance.",
            },
		},
		["recipe"]			= {"Manamune"},
		["buy"]				= "=>Manamune",
		["sell"]			= "=>Manamune",
	},
	["Nashor's Tooth"] = {
		["id"]				= 2151,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["as"]				= 50,
			["ap"]				= 80,
		},
		["effects"]			= {
        	["pass2"]			= {   
        		["name"]		= "Gnaw",
               	["unique"]		= true,
               	["description"]	= "Basic attacks against champions deal {{as|15 {{as|(+ 20% AP)}} '''bonus''' magic damage|mdamage}}.",
            },
		},
		["recipe"]			= {"Fiendish Codex", "Blasting Wand", "Recurve Bow"},
		["buy"]				= 2900,
	},
	["Navori Quickblades"] = {
		["id"]				= 2271,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 40,
			["crit"]			= 25,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Deft Strikes",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|on-attack}} {{sti|ah|reduce}} the '''remaining''' cooldowns your basic abilities by 15%.",
            },
		},
		["recipe"]			= {"Dagger", "Dagger", "Zeal"},
		["buy"]				= 2650,
	},
	["Needlessly Large Rod"] = {
		["id"]				= 2124,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 65,
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 1400,
	},
	["Negatron Cloak"] = {
		["id"]				= 2309,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["mr"]				= 40,
		},
		["recipe"]			= {"Null-Magic Mantle"},
		["buy"]				= 900,
	},
	["Noonquiver"] = {
		["id"]				= 2233,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 25,
			["crit"]			= 15,
		},
		["recipe"]			= {"Long Sword", "Brawler's Gloves"},
		["buy"]				= 1300,
	},
	["Null-Magic Mantle"] = {
		["id"]				= 1033,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["mr"]				= 20,
		},
		["buy"]				= 500,
	},
	["Oblivion Orb"] = {
		["id"]				= 2153,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 35
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Grievous Wounds",
               	["unique"]		= true,
               	["description"]	= "Dealing {{as|magic damage}} to enemy champions inflicts 40% {{WRtip|Grievous Wounds}} for 3 seconds.",
            },
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 900,
	},
	["Oceanid's Trident"] = {
		["id"]				= 2170,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ap"]				= 80,
			["hp"]				= 200,
			["ah"]				= 10,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Lethal Weapon",
               	["unique"]		= true,
               	["description"]	= "Dealing ability damage to an enemy champion ''afflicts'' them for 3 seconds, reducing their active {{WRtip|shields}} strength as well as any others they gain.",
               	["description2"]= "Single-target abilities inflict 40% (+ 5% {{as|per 100 AP}}) reduction, capped at 60%. Area-of-effect abilities inflict 25% (+ 5% {{as|per 100 AP}}) reduction, capped at 45%.",
            },
		},
		["recipe"]			= {"Fiendish Codex", "Blasting Wand", "Ruby Crystal"},
		["buy"]				= 2600,
	},
	["Overlord's Bloodmail"] = {
		["id"]				= 2378,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 30,
			["hp"]				= 450,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Tyranny",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|'''bonus''' attack damage}} equal to {{as|{{fd|2.5}}% '''bonus''' health}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Retribution",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|'''bonus''' attack damage}} equal to {{as|{{pp|0 to 9 by 1|0 to 70|key=%|key1=%|type='''missing''' health|color=hp}} of your '''total''' AD|ad}} from other sources.",
            },
		},
		["recipe"]			= {"Jaurim's Fist", "Jaurim's Fist"},
		["buy"]				= 3200,
	},
	["Perplexity"] = {
		["id"]				= 0000,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ap"]				= 85,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Haste",
               	["unique"]		= true,
               	["description"]	= "{{as|+5% move speed}}.",
            },
            ["pass2"]			= {
        		["name"]		= "Giant Slayer",
               	["unique"]		= true,
               	["description"]	= "You deal {{pp|0 to 30|0 to 3000 by 200|key=%|label1= target's '''bonus''' health}} increased damage against champions.",
            },
		},
		["recipe"]			= {"Aether Wisp", "Blasting Wand"},
		["buy"]				= 3000,
	},
	["Phage"] = {
		["id"]				= 2227,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 15,
			["hp"]				= 150,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Rage",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|on-hit}} grant {{as|+{{rd|20|10}} '''bonus''' move speed}} for 2 seconds. Killing a unit grants {{as|+{{rd|60|30}} '''bonus''' move speed}}. Bonuses do not stack.",
            },
		},
		["recipe"]			= {"Long Sword"},
		["buy"]				= 1000,
	},
	["Phantom Dancer"] = {
		["id"]				= 2260,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 40,
			["crit"]			= 25,
			["ms"]				= 7,
		},
		["effects"]			= {
        	["pass2"]			= {   
        		["name"]		= "Spectral Waltz",
               	["unique"]		= true,
               	["description"]	= "Your next basic attack against a champion will grant stack of ''Spectral Waltz'' for 6 seconds, up to 5 stacks. For each stack, gain {{as|6% '''bonus''' attack speed}} and {{as|1% '''bonus''' move speed}}, for a total of {{as|30% '''bonus''' attack speed}} and {{as|5% '''bonus''' movement speed}} .",
            },
		},
		["recipe"]			= {"Dagger", "Dagger", "Zeal"},
		["buy"]				= 2650,
	},
	["Pickaxe"] = {
		["id"]				= 2235,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 20,
		},
		["recipe"]			= {"Long Sword"},
		["buy"]				= 800,
	},
	["Plated Steelcaps"] = {
		["id"]				= 2406,
		["tier"]			= 2,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 20,
			["hp"]				= 150,
			["hp5"]				= 50,
			["msflat"]			= 45,
		},
			["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Block",
               	["unique"]		= true,
               	["description"]	= "Reduces damage from champion attacks by 10%",
            },
		},
		["recipe"]			= {"Boots of Speed", "Ruby Crystal"},
		["buy"]				= 1200,
	},
    ["Profane Hydra"] = {
        ["id"]                  = 0000,
		["type"]			= {"Special"},
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true
		},
        ["stats"] = {
            ["ad"]             = 55,
            ["armpenflat"]     = 18,
            ["ah"]			   = 10,
        },
        ["effects"] = {
        	["pass"]				= {   
        		["name"]		= "Spectral Ring",
               	["unique"]		= true,
               	["description"] = "Basic attacks deal {{as|%40 '''AD'''}} {{as|physcial damage|pdamage}} as splash damage to nearby enemies."
            },
        	["pass2"]				= {   
        		["name"]		= "Heretical Cleave",
               	["unique"]		= true,
               	["description"] = "Deal an additional {{as|%120 '''AD'''}} {{as|physical damage|pdamage}} as splash damage to nearby enemies.",
               	["description2"] = "{{as|Empowered attacks|buzzword}} ignore this passive cooldown.",
               	["cd"]			 = "8",
            },
        },
        ["recipe"]              = {"Serrated Dirk", "Caulfield's Warhammer"},
        ["buy"]                 = 3000,
    },
	["Psychic Projector"] = {
		["id"]				= 2177,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= true,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["ap"]				= 70,
			["hp"]				= 300,
		},
		["effects"]			= {
        	["pass2"]			= {
        		["name"]		= "Conversion",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|ability power}} equal to {{as|{{fd|3.5}}% '''bonus''' health}}, up to {{as|400|ability power}}.",
            },
        	["pass3"]			= {
        		["name"]		= "Projection",
               	["unique"]		= true,
               	["description"]	= "When you have at least {{as|950 '''bonus''' health}}, gain {{as|{{sti|'''bonus''' armor}}}} equal to {{as|20% AP}}, and {{as|{{sti|'''bonus''' magic resist}}}} equal to {{as|10% AP}}, stacking up to {{as|80 AR}} and {{as|40 MR}}.",
            },
		},
		["recipe"]			= {"Needlessly Large Rod", "Kindlegem"},
		["buy"]				= 3200,
	},
	["Quicksilver Sash"] = {
		["id"]				= 2295,
		["tier"]			= 2,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["mr"]				= 30,
		},
		["effects"]			= {
        	["act"]				= {   
        		["name"]		= "Quicksilver",
               	["unique"]		= true,
               	["description"]	= "{{WRtip|Cleanse}} all {{WRtip|crowd control}} (except {{WRtip|Airborne}}) effects, and gain {{WRtip|Cc-immunity}} for {{fd|0.25}} seconds.",
				["cd"]			= "60",
            },
        	["pass"]			= {   
        		["name"]			= "Perseverance",
               	["unique"]			= true,
               	["description"]		= "After {{Sbc|Quicksilver}} ends, gain {{sti|Tenacity|30% Tenacity}} and {{sti|slow resist|30% slow resist}} for {{fd|1.5}} seconds.",
            },

		},
		["recipe"]			= {"Null-Magic Mantle"},
		["buy"]				= 1100,
	},
	["Rabadon's Deathcap"] = {
		["id"]				= 2145,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 130,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Overkill",
               	["unique"]		= true,
               	["description"]	= "Increases {{as|ability power}} by {{as|30%|ap}}.",
            },
		},
		["recipe"]			= {"Needlessly Large Rod", "Needlessly Large Rod"},
		["buy"]				= 3400,
	},
	["Rapid Firecannon"] = {
		["id"]				= 2250,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
		},
		["stats"]			= {
			["as"]				= 40,
			["crit"]			= 25,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		  = "Sharpshooter",
               	["unique"]		  = true,
               	["description"]	  = "Your movement and basic attacks will generate stacks of ''Energy'', stacking up to 100. At maximum stacks,your next basic attack will consume them all to deal {{as|80|magic damage}} {{as|'''bonus''' magic damage}} and activate all ''{{WRtip|Energized}}'' effects.",
               	["description2"]  = "''{{WRtip|Energized}}'' attacks gain 150 '''bonus''' attack range."
            },
        },
		["recipe"]			= {"Kircheis Shard", "Zeal"},
		["buy"]				= 2650,
	},
	["Radiant Virtue"] = {
		["id"]				= 2377,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 10,
			["armor"]			= 30,
			["mr"]				= 30,
			["hp"]				= 300,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Guiding Light",
               	["unique"]		= true,
               	["description"]	= "Upon casting your ultimate, you enter ''Transcended'' for 6 seconds, increasing your {{as|'''maximum''' health by 10%}}. You also emit an aura that {{WRtip|heals}} nearby allied champions equal to{{ft|{{as|{{ap|2.5*7}}% of your '''maximum''' health}} over the duration.|{{as|{{fd|2.5}}% of your '''maximum''' health}} every second.}}{{WRtip|Ranged}} champions take 50% reduced healing.",
               	["cd"]			= "60",
				["range"]		= "1200",
            },
		},
		["recipe"]			= {"Giant's Belt", "Cloth Armor", "Null-Magic Mantle"},
		["buy"]				= 2650,
	},
	["Randuin's Omen"] = {
		["id"]				= 2345,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 75,
			["hp"]				= 400,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Resilience",
               	["unique"]		= true,
               	["description"]	= "Reduce incoming damage from {{WRtip|critical strikes}} by 30%.",
            },

        	["pass2"]			= {   
        		["name"]		= "Countercurrent",
               	["unique"]		= true,
               	["description"]	= "Being {{WRtip|critical strike|critically struck}} by {{as|physical damage}} will generate a stack for 5 seconds, refreshing on subsequent hits and stacking up to 4 times.",
               	["description2"] = "Each stack grants {{as|{{sti|5% '''bonus''' move speed}}}} and {{WRtip|slow resist|5% Slow resist}}, up to a maximum of {{as|{{sti|{{ap|5*4}}% '''bonus''' move speed}}}} and {{WRtip|slow resist|{{ap|5*4}}% Slow resist}}",
            },
		},
		["recipe"]			= {"Warden's Mail", "Giant's Belt"},
		["buy"]				= 2800,
	},
	["Recurve Bow"] = {
		["id"]				= 2206,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 20,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Reinforced",
               	["unique"]		= true,
               	["description"]	= "Basic attacks deal {{as|15 '''bonus''' physical damage}} {{WRtip|on-hit}}.",
            },
		},
		["recipe"]			= {"Dagger"},
		["buy"]				= 900,
	},
	["Redemption"] = {
		["id"]				= 2611,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 40,
			["mp5"]				= 50,
			["hsp"]				= 8,
		},
		["effects"]			= {
            ["act"] = {   
                ["name"]        = "Intervention",
                ["unique"]      = true,
                ["description"] = "Call upon as beam of light to strike upon the target location after {{fd|2.5}} seconds, granting {{WRtip|sight}} of the area for the duration. Allies within the area are {{WRtip|heal|healed}} for {{pp|150 to 350 for 15|type= ally's level|label1= level|color=heal}}, while enemy champions within take {{as|10% of target's '''maximum''' health}} as {{as|true damage}}. '''Can be cast while [[death|dead]].'''",
                ["cd"]          = "60",
                ["range"]       = "3000",
            },
        },
		["recipe"]			= {"Fiendish Codex", "Forbidden Idol"},
		["buy"]				= 2450,
	},
	["Relic Shield"] = {
		["id"]				= 2107,	
		["tier"]			= 1,
		["limit"]			= "{{sbc|Tribute}} charges are disabled while near allies with {{sbc|Quest}} items.",
		["itemlimit"]		= "Quest",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {	
			["hp"]				= 125,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Sentry",
               	["unique"]		= true,
               	["description"]	= "You deal 1 '''bonus''' damage against {{WRi|Warding Totem}} revealed by {{WRi|Sweeping Lens}}, {{WRi|Control Ward}}, or {{ui|Scryer's Bloom}}.",
            },
            ["pass2"]			= {
        		["name"]		= "Restraint",
               	["unique"]		= true,
               	["description"]	= "You earn 50% reduced gold from killing {{WRtip|minions}} and {{WRtip|monsters}}. Killing {{WRtip|minions}} will also grant {{g|100% kill gold|wr=true}} to the nearby ally.",
            },
        	["pass3"]			= {
        		["name"]		= "Tribute",
               	["unique"]		= true,
               	["description"]	= "Generates a charge every 30 seconds, up to 3 charges. Consuming a charge grants {{g|65|wr=true}} and {{WRtip|heals}} for {{pp|color=health|type='''missing''' health|20 to 80 for 11|0 to 100|key1=%}}, and grants 1 permanent stack of ''Tribute'' to the nearest allied champion. Certain activities near an allied champion will consume charges:",
               	["description2"]= "<ul><li>Damaging attacks and abilities against enemy {{WRtip|champions}} and {{WRtip|turrets}}.</li><li>Attacking a minion below 65% health. This also {{WRtip|execute|executes}} them.</li><li>When a nearby minion is killed while you have 3 charges. This also grants {{g|100% kill gold|wr=true}} to the nearby ally.</li></ul>",
            },
        	["pass4"]			= {
        		["name"]		= "Quest",
               	["unique"]		= true,
               	["description"]	= "Earn {{g|750|wr=true}} using {{sbc|Quest}} items to upgrade to {{WRi|Bulwark of the Mountain}}.",
            },
		},
		["buy"]				= 500,
	},
	["Riftmaker"] = {
		["id"]				= 2168,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["ap"]				= 80,
			["hp"]				= 350,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Void Corruption",
               	["unique"]		= true,
               	["description"]	= "For each second in combat with champions, deal 2% increased damage, stacking up to 4 times for a total of 8% increased damage. At maximum stacks, gain {{as|{{rd|10%|6%}} omnivamp}}.",
            },
            ["pass2"]			= {   
        		["name"]		= "Void Infusion",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|ability power}} equal to {{as|2% bonus Health| Health}}.",
            },
		},
		["recipe"]			= {"Haunting Guise", "Fiendish Codex"},
		["buy"]				= 3100,
	},
	["Ring of Revelation"] = {
		["id"]				= 2113,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 5,
		},
		["buy"]				= 300,
	},
    ["Rite of Ruin"] = {
        ["id"]                  = 0000,
        ["tier"]                = 3,
        ["type"]				= {"Special"},
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
        ["stats"] = {
            ["ap"]              = 60,
            ["ah"]              = 20,
            ["crit"]            = 25,
        },
        ["effects"] = {
            ["pass"] = {
                ["name"]        = "Wrath and Ruin",
                ["unique"]      = true,
                ["description"] = "Casting an [[Champion ability|ability]] grants {{sti|{{fd|2.5}}% {{as|critical strike chance}}}} for 6 seconds, stacking up to 8 times for a maximum of {{sti|critical strike chance|20%}}.",
            },
            ["pass2"] = {
                ["name"]        = "Salvage the Wreckage",
                ["unique"]      = true,
                ["description"] = "Casting an ability has a {{pp|key=%|key1=%|type=critical strike chance|0 to 100 for 11|0 to 100|formula=1% per 1% critical strike chance, capped at 100% critical strike chance}} chance to grant you or your ally a {{WRtip|shield}} for 3 seconds that absorbs 30 {{as|(+ 50% AP)}} damage.",
            },
        },
        ["recipe"]			= {"Fiendish Codex", "Fiendish Codex", "Brawler's Gloves"},
        ["buy"]                 = 3000,
    },
	["Rod of Ages"] = {
		["id"]				= 2147,
		["tier"]			= 3,
		["itemlimit"]		= "Eternity",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 50,
			["hp"]				= 350,
			["mana"]			= 400,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Eternity",
               	["unique"]		= true,
               	["description"]	= "Restore {{as|mana}} equal to 20% of incoming damage from champions, and {{sti|{{as|heal}}}} for an amount equal to {{as|20% of mana spent}}, up to 25 per cast; toggle abilities can only heal for up to 25 per second.",
            },
        	["pass2"]			= {
        		["name"]		= "Veteran",
        		["unique"]		= true,
               	["description"]	= "This item gains {{as|20 '''bonus''' health}}, {{as|40 '''bonus''' mana}} and {{as|4 ability power}} every 15 seconds, stacking up to 10 times for a maximum of {{as|150 '''bonus''' health}}, {{as|300 '''bonus''' mana}} and {{as|40 ability power}}.",
            },
		},
		["recipe"]			= {"Blasting Wand", "Catalyst of Aeons"},
		["buy"]				= 2600,
	},
	["Ruby Crystal"] = {
		["id"]				= 1028,
		["tier"]			= 1,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 150,
		},
		["buy"]				= 500,
	},
	["Runaan's Hurricane"] = {
		["id"]				= 2251,
		["tier"]			= 3,
		["limit"]			= "Can only be purchased by {{WRtip|ranged}} champions.",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 35,
			["crit"]			= 25,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Wind's Fury",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|on-attack}} fire additional bolts at up to 2 enemies in front of you (180{{degree}}), each dealing {{as|55% AD}} {{as|physical damage}}. Bolts apply {{WRtip|on-hit}} effects at 100% effectiveness and are affected by {{WRtip|critical strike}} modifiers.",
            },
		},
		["recipe"]			= {"Zeal", "Kircheis Shard"},
		["buy"]				= 2650,
	},
	["Rylai's Crystal Scepter"] = {
		["id"]				= 2146,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 65,
			["hp"]				= 350,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Icy",
               	["unique"]		= true,
               	["description"]	= "Your damaging active abilities and {{as|empowered|buzzword}} attacks {{WRtip|slow}} enemies hit by 30% for {{fd|0.75}} seconds.",
            },
		},
		["recipe"]			= {"Blasting Wand", "Giant's Belt", "Amplifying Tome"},
		["buy"]				= 2700,
	},
	["Seeker's Armguard"] = {
		["id"]				= 2130,
		["tier"]			= 2,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 35,
			["armor"]			= 20
		},
		["effects"]			= {
        	["act"]				= {   
        		["name"]		= "Stasis",
               	["unique"]		= true,
               	["description"]	= "Enter {{WRtip|stasis}} for {{fd|2.5}} seconds.",
               	["description2"]= "{{sbc|Stasis:}} {{tip data/Wr stasis|pst2|description}}",
				["cd"]			= "150",
            },
		},
		["recipe"]			= {"Amplifying Tome", "Cloth Armor"},
		["buy"]				= 1400,
	},
	["Seraph's Embrace"] = {
		["id"]				= 2154,
		["tier"]			= 4,
		["itemlimit"]		= "Tear of the Goddess",
		["itemlimit2"]		= "Lifeline",
		["menu"]			= "=>Archangel's Staff",
		["stats"]			= {
			["ah"]				= 25,
			["ap"]				= "=>Archangel's Staff",
			["mana"]			= 1200,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|ability power}} equal to {{as|2% '''maximum''' mana}}. Refunds {{as|25% of mana spent}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Lifeline",
               	["unique"]		= true,
               	["description"]	= "If you would take damage that would reduce you {{as|below 35% '''maximum''' health}}, you first gain a {{WRtip|shield}} equal to {{as|(16% '''current''' mana)}} lasting 2 seconds, which consumes {{as|15% '''current''' mana}}.",
				["cd"]			= "70",
            },
		},
		["recipe"]			= {"Archangel's Staff"},
		["buy"]				= "=>Archangel's Staff",
		["sell"]			= "=>Archangel's Staff",
	},
	["Serpent's Fang"] = {
		["id"]				= 2274,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 10,
			["ad"]				= 50,
			["armpenflat"]		= 15,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Shield Reaver",
               	["unique"]		= true,
               	["description"]	= "Dealing damage to an enemy champion ''afflicts'' them for 3 seconds, reducing their active {{WRtip|shield}} strength as well as any others they gain.",
               	["description2"]= "{{WRtip|Melee}} champions inflict 40% (+ 10% {{as|per 100 '''bonus''' AD}}) reduction, capped at 60%. {{WRtip|Ranged}} champions inflict 25% (+ 10% {{as|per 100 '''bonus''' AD}}) reduction, capped at 45%.",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Serrated Dirk"},
		["buy"]				= 2800,
	},
	["Serrated Dirk"] = {
		["id"]				= 2209,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 20,
			["armpenflat"]		= 10,
		},
		["recipe"]			= {"Long Sword"},
		["buy"]				= 1000,
	},
	["Serylda's Grudge"] = {
		["id"]				= 2269,
		["tier"]			= 3,
		["itemlimit"]		= "Anti-armor",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["armpen"]			= 35,
			["ah"]				= 15,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Icy",
               	["unique"]		= true,
               	["description"]	= "Your ability damage and {{as|empowered|buzzword}} attacks {{WRtip|slow}} affected units below {{as|60% of your '''maximum''' health}} by 30% for 1 second.",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Last Whisper"},
		["buy"]				= 3100,
	},
	["Sheen"] = {
		["id"]				= 2122,
		["tier"]			= 2,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= true,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 10,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Spellblade",
               	["unique"]		= true,
               	["description"]	= "After using an ability, your next basic attack within 10 seconds deals {{as|'''bonus''' physical damage}} {{WRtip|on-hit}} equal to {{as|100% '''base''' AD}}.",
               	["description2"]= "The damage is reduced to 50% against structures.",
				["cd"]			= "{{fd|1.5}} (post-effect)",
            },
		},
		["recipe"]			= {"Ring of Revelation"},
		["buy"]				= 800,
	},
	["Shurelya's Battlesong"] = {
		["id"]				= 2381,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 20,
			["ap"]				= 55,
			["mp5"]				= 50,
			["ms"]				= 4,
		},
		["effects"]			= {
            ["act"] = {   
                ["name"]        = "Inspiring Speech",
                ["unique"]      = true,
                ["description"] = "Grant you and nearby allies within 800 units {{as|30% '''bonus''' movement speed}} for 4 seconds",
                ["cd"]          = "60",
            },
        },
		["recipe"]			= {"Bandleglass Mirror", "Aether Wisp"},
		["buy"]				= 2500,
	},
	["Soul Weep"] = {
		["id"]				= 2904,
		["tier"]			= 3,
		["type"]			= {"Special"},
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
			["aram_hextech"]	= true,
		},
		["stats"]			= {
			["ad"]				= 40,
			["as"]				= 25,
			["crit"]			= 25,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Soulshatter Shot",
               	["unique"]		= true,
               	["description"]	= "Your basic attacks against enemy champions have a 25% chance to convert {{pp|45 to 75|0 to 100 for 11|key=%|color= critical rate|type= critical rate}} damage into {{as|true damage}}.",
            },
            ["pass2"]			= {
        		["name"]		= "Dignity",
               	["unique"]		= true,
               	["description"]	= "While [[Combat status|out-of-combat]], your first basic attack against an enemy champion gains {{sti|100% '''bonus''' attack speed}}.",
            },
		},
		["recipe"]			= {"Hearthbound Axe", "Noonquiver"},
		["buy"]				= 3000,
	},
    ["Spectral Cutlass"] = {
        ["id"]                  = 0000,
		["type"]				= {"Special"},
		["itemlimit"]		= "Active",
        ["tier"]                = 3,
        ["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["modes"]			= {
			["classic_5v5"]	    = false,
		},
        ["stats"] = {
            ["ad"]             = 55,
            ["armpenflat"]     = 20,
        },
        ["effects"] = {
        	["act"]				= {   
        		["name"]		= "Soul Anchor",
               	["unique"]		= true,
               	["description"] = " Mark your current location and {{WRtip|Dash}} forward. After 4 seconds, you automatically {{WRtip|Blink}} to the marked location after a {{fd|0.5}}-second delay. ''Soul Anchor'' may be recast within its duration to manually blink to the marked location after the same delay.",
               	["cd"]			= "45"
            },
        },
        ["recipe"]              = {"Serrated Dirk", "Long Sword", "Long Sword"},
        ["buy"]                 = 3000,
    },
	["Spear of Shojin"] = {
		["id"]				= 2281,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["hp"]				= 450,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Dragonforce",
               	["unique"]		= true,
               	["description"]	= "{{as|+20 basic ability haste}}.",
            },
        	["pass2"]			= {   
        		["name"]		= "Focused Will",
               	["unique"]		= true,
               	["description"]	= "Dealing damage against enemy champions or monsters will increase your ability and passive damage by 3% for 6 seconds, stacking up to 12%.",
            },
		},
		["recipe"]			= {"Jaurim's Fist", "Jaurim's Fist"},
		["buy"]				= 3100,
	},
	["Spectral Sickle"] = {
		["id"]				= 2111,	
		["tier"]			= 1,
		["limit"]			= "{{sbc|Tribute}} charges are disabled while near allies with {{sbc|Quest}} items.",
		["itemlimit"]		= "Quest",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Sentry",
               	["unique"]		= true,
               	["description"]	= "You deal 1 '''bonus''' damage against {{WRi|Warding Totem}} revealed by {{WRi|Sweeping Lens}}, {{WRi|Control Ward}}, or {{ui|Scryer's Bloom}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Versatile",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|10 attack damage}} or {{as|20 ability power}} (Adaptive).",
            },
            ["pass3"]			= {
        		["name"]		= "Restraint",
               	["unique"]		= true,
               	["description"]	= "You earn 50% reduced gold from killing {{WRtip|minions}} and {{WRtip|monsters}}. Killing {{WRtip|minions}} will also grant {{g|100% kill gold|wr=true}} to the nearby ally.",
            },
        	["pass4"]			= {
        		["name"]		= "Tribute",
               	["unique"]		= true,
               	["description"]	= "Generates a charge every 30 seconds, up to 3 charges. Consuming a charge grants {{g|65|wr=true}} and {{WRtip|heals}} for {{pp|color=health|type='''missing''' health|20 to 80 for 11|0 to 100|key1=%}}, and grants 1 permanent stack of ''Tribute'' to the nearest allied champion. Certain activities near an allied champion will consume charges:",
               	["description2"]= "<ul><li>Damaging attacks and abilities against enemy {{WRtip|champions}} and {{WRtip|turrets}}.</li><li>Attacking a minion below 65% health. This also {{WRtip|execute|executes}} them.</li><li>When a nearby minion is killed while you have 3 charges. This also grants {{g|100% kill gold|wr=true}} to the nearby ally.</li></ul>",
            },
        	["pass5"]			= {
        		["name"]		= "Quest",
               	["unique"]		= true,
               	["description"]	= "Earn {{g|750|wr=true}} using {{sbc|Quest}} items to upgrade to {{WRi|Black Mist Scythe}}.",
            },
		},
		["buy"]				= 500,
	},
	["Spectre's Cowl"] = {
		["id"]				= 2324,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["hp"]				= 175,
			["mr"]				= 20,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Spectral Visit",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|150% '''base''' health regen}} for 10 seconds after taking damage from an enemy champion.",
            },
		},
		["recipe"]			= {"Null-Magic Mantle"},
		["buy"]				= 1100,
	},
    ["Spellslinger's Shoes"] = {
		["id"]				= 2417,
		["tier"]			= 3,
		["type"]			= {"Boots"},
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 35,
			["mp5"]				= 100,
			["msflat"]			= "=>Boots of Mana",
			["mpenflat"]		= 18,
			["mpen"]			= 8,
		},
		["effects"]			= {
           	["pass"]			= {
        		["name"]		= "Big Bully",
               	["unique"]		= true,
               	["description"]	= "Your attacks and abilities deal {{as|18 '''bonus''' true damage}} against minions.",
            },
			["pass2"]			= {
        		["name"]		= "Equilibrium",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|+50% '''base''' health regeneration}} if you do not use {{sti|mana}}.",
            },
		},
		["recipe"]			= {"Boots of Mana"},
		["buy"]				= 2200,
	},
	["Staff of Flowing Waters"] = {
		["id"]				= 2160,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["ap"]				= 50,
			["hsp"]             = 8,
			["mp5"]             = 50,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Rapids",
               	["unique"]		= true,
               	["description"]	= "{{as|{{sti|Healing}}|heal}} or {{WRtip|shielding}} another allied champion grants both of you {{as|15 ability haste}} and {{as|40 ability power}} for 6 seconds."
            }
		},
		["recipe"]			= {"Fiendish Codex", "Forbidden Idol"},
		["buy"]				= 2400,
	},
	["Statikk Shiv"] = {
		["id"]				= 2240,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= true,
			["defense"]			= false,
		},
		["stats"]			= {
			["as"]				= 30,
			["ad"]				= 40,
			["ap"]				= 40,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Electroshock",
               	["unique"]		= true,
               	["description"]	= "basic attacks grant 7 extra ''{{WRtip|Energized}}'' stacks.",
            },
        	["pass2"]			= {   
        		["name"]		= "Electrospark",
               	["unique"]		= true,
               	["description"]	= "Your movement and basic attacks will generate stacks of ''Energy'', stacking up to 100. At maximum stacks, your next basic attack will consume them all to fire a chain of lightning to {{pp|4 to 7 by 1|1;5;10;15}} targets, dealing {{as|60 '''bonus''' magic damage}} (increased to {{as|90 '''bonus''' magic damage}} against minions and monsters) and applying ''{{WRtip|on-hit}}'' effects to secondary bounce targets.",
            },
		},
		["recipe"]			= {"Pickaxe", "Aether Wisp", "Kircheis Shard"},
		["buy"]				= 2900,
	},
	["Sterak's Gage"]	= {
		["id"]				= 2350,
		["tier"]			= 3,
		["itemlimit"]		= "Lifeline",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 400,
			["tenacity"]		= 20,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Heavy Handed",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|'''bonus''' attack damage}} equal to {{as|50% '''base''' AD}}.",
            },
        	["pass2"]			= {   
        		["name"]		= "Lifeline",
               	["unique"]		= true,
               	["description"]	= "If you would take damage that would reduce you {{as|below 35% '''maximum''' health}}, you first gain a {{WRtip|shield}} equal to {{as|75% '''bonus''' health}} decaying over 5 seconds.",
				["cd"]			= "70",
            },
        	["pass3"]			= {   
        		["name"]		= "Sterak's Fury",
               	["unique"]		= true,
               	["description"]	= "Triggering {{sbc|Lifeline}} will increase size and empowers you for 8 seconds.",
            },
		},
		["recipe"]			= {"B. F. Sword", "Jaurim's Fist"},
		["buy"]				= 3200,
	},
	["Stormrazor"] = {
		["id"]				= 2288,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 50,
			["as"]				= 20,
			["crit"]			= 25,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Bolt",
               	["unique"]		= true,
               	["description"]	= "Your movement and basic attacks will generate stacks of ''Energy'', stacking up to 100.",
               	["description2"]	= "At maximum ''Energy'' stacks, your next basic attack will consume them all to deal {{as| 100 '''bonus''' magic damage}} and grant you {{as|35% '''bonus''' move speed}} for {{fd|1.5}} seconds.",
            },
		},
		["recipe"]			= {"Kircheis Shard", "B. F. Sword", "Brawler's Gloves" },
		["buy"]				= 3000,
	},
	["Stormsurge"] = {
		["id"]				= 2701,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ap"]				= 90,
			["mpenflat"]	    = 15,
			["ms"]				= 5,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Stormraider",
               	["unique"]		= true,
               	["description"] = "Dealing damage to an enemy champion equal to {{as|25% of their '''maximum''' health}} within {{fd|2.5}} seconds will inflict them with ''Squall'' and grant you {{as|25% '''bonus''' move speed}} for 2.5 seconds.",
                ["cd"]          = "25 (starts on application)",
            },
        	["pass2"]			= {   
        		["name"]		= "Squall",
               	["unique"]		= true,
               	["description"] = "After {{fd|2}} seconds of having applied ''Squall'', strike the target with lightning, dealing {{as|125 {{as|(+ 10% AP)}} magic damage}} to them. If the target dies before being struck, they emit an electric field instantly that shocks nearby enemy champions, dealing the same damage and granting you {{g|25|wr= true}}.",
            },
		},
		["recipe"]			= {"Aether Wisp", "Hextech Alternator"},
		["buy"]				= 2800,
	},
	["Stridebreaker"] = {
		["id"]				= 2293,
		["tier"]			= 3,
		["itemlimit"]		= "Active",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]		= 400,
			["ad"]	    = 40,
			["as"]		= 25,
		},
		["effects"]			= {
        	["act"]				= {   
        		["name"]		= "Breaking Shockwave",
               	["unique"]		= true,
               	["description"]	= "{{WRtip|Dash}} in the target direction (200-range), dealing {{as|100% AD}} {{as|physical damage}} and {{WRtip|slow|slowing}} nearby enemies by 40% for 3 seconds.",
				["cd"]			= "25",
				["range"]        = "400",
            },
            ["pass"]				= {   
        		["name"]		= "Stride",
               	["unique"]		= true,
               	["description"]	= "Gain {{as| 20 '''bonus''' movement speed}} for 2 seconds when you deal {{as|physical damage}}.",
            },
		},
		["buy"]				= 3100,
		["recipe"]			= {"Phage", "Jaurim's Fist", "Dagger"},
	},
	["Sundered Sky"] = {
		["id"]				= 2287,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["ah"]				= 15,
			["hp"]				= 350,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Lightshield Strike",
               	["unique"]		= true,
               	["description"]	= "Your next basic attack against a champion will {{WRtip|critically strike}} for {{tt|160% damage|Affected by critical damage modifiers}} and {{WRtip|heal}} you equal to {{as|125% '''base''' AD}} {{as|(+ 6% '''missing''' health)}}.",
				["cd"]			= "6 (per target)",
            },
		},
		["recipe"]			= {"Caulfield's Warhammer", "Jaurim's Fist"},
		["buy"]				= 2900,
	},
	["Sunfire Aegis"] = {
		["id"]				= 2341,
		["tier"]			= 3,
		["itemlimit"]		= "Immolate",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["armor"]			= 40,
			["hp"]				= 350,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Immolate",
               		["unique"]		= true,
               		["description"]	= "While in combat, deal {{as|(+ {{fd|1.5}}% '''bonus''' health)}} {{as|magic damage}} per second to nearby enemies, increased to 130% against {{WRtip|monsters}}, and {{pp|175 to 250 for 15|key=%}} against {{WRtip|minions}}.",
					["range"]        = "325",
            	},
		},
		["recipe"]			= {"Bami's Cinder", "Chain Vest"},
		["buy"]				= 2900,
	},
	["Sweeping Lens"] = {
		--["id"]				= ,
		["type"]			= {"Trinket"},
		["limit"]			= "trinket",
		["effects"]			= {
        	["act"]			= {   
               	["description"]	= "Scan your surroundings for 10 seconds, granting {{WRtip|obscured vision}} of enemy units within that are not {{WRtip|sight|visible}}.",
               	["description2"]= "Stealthed {{WRtip|wards}} and {{WRtip|stealthed trap|traps}} are {{WRtip|true sight|revealed}}. Stealthed wards are also {{WRtip|disabled ward|disabled}}, lingering for 2 seconds after no longer being revealed.",
				["cd"]			= "75",
               	["range"]		= "600",
            },
		},
	},
	["Terminus"] = {
		["id"]				= 2285,
		["tier"]			= 3,
		["itemlimit"]		= "Anti-armor",
		["itemlimit2"]		= "Anti-magic Resist",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 35,
			["as"]				= 35,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Shadow",
               	["unique"]		= true,
               	["description"]	= "Basic attack deal {{as|30 '''bonus''' magic damage}} {{WRtip|on-hit}}."
            },
        	["pass2"]			= {
        		["name"]		= "Juxtaposition",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|on-hit}} against champions alternate between ''Light'' and ''Dark'' hits, each granting a bonus for 5 seconds that stacks up to 3 times.",
               	["description2"]	= "''Light'' hits grant {{pp|5 to 8 for 15}} {{as|'''bonus''' armor}} and {{as|'''bonus''' magic resist}} while ''Dark'' hits grant 10% {{as|armor penetration}} and {{as|magic penetration}}, for a total of {{pp|5*3 to 8*3 for 15}} '''bonus''' resistances and 30% penetration at maximum stacks of each.",
            },
		},
		["recipe"]			= {"Hearthbound Axe", "Recurve Bow"},
		["buy"]				= 3000,
	},
	["The Collector"] = {
		["id"]				= 2280,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]			= 50,
			["crit"]		= 25,
			["armpenflat"]	= 10,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Death and Taxes",
               	["unique"]		= true,
               	["description"]	= "When you deal damage that would reduce a champion below {{as|5% of their '''maximum''' health}}, you {{WRtip|execute}} them. Champion kills grant you an additional {{g|25|wr=true}} and permanently increase the execution threshold by {{as|0.1%|health}}.",
            },
		},
		["recipe"]			= {"Noonquiver", "Serrated Dirk"},
		["buy"]				= 3000,
	},
	["Tear of the Goddess"] = {
		["id"]				= 2121,
		["tier"]			= 1,
		["itemlimit"]		= "Tear of the Goddess",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["mana"]			= 200,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Refunds {{as|10% of mana spent}}.",
            },
        	["pass2"]			= {   
        		["name"]		= "Mana Charge",
               	["unique"]		= true,
               	["description"]	= "Generates a charge every {{fd|3.3}} seconds, up to 3 charges. Each mana expenditure consumes a charge and grants {{as|+16 mana}}, stacking up to {{as|700 mana}}.",
            },
		},
		["buy"]				= 400,
	},
	["Thornmail"] = {
		["id"]				= 2348,
		["tier"]			= 3,
		["itemlimit"]		= "Thorns",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 75,
			["hp"]				= 200,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Thorns",
               	["unique"]		= true,
               	["description"]	= "When struck by a basic attack {{WRtip|on-hit}}, deal {{as|20 {{as|(+ 6% '''bonus''' armor)}} {{as|(+ 1% '''bonus''' health)}} magic damage}} to the attacker.",
            },
        	["pass2"]			= {   
        		["name"]		= "Entwine",
               	["unique"]		= true,
               	["description"]	= "When struck by an enemy champion's basic attack, or dealing any damage to them, you inflict them with {{WRtip|grievous wounds|50% Grievous Wounds}} for 3 seconds.",
            },
		},
		["recipe"]			= {"Bramble Vest", "Chain Vest"},
		["buy"]				= 2850,
	},
	["Titanic Hydra"] = {
		["id"]				= 2367,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 40,
			["hp"]				= 450,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Cleave",
               	["unique"]		= true,
               	["description"]	= "Your next basic attack {{WRtip|on-hit}} will deal {{as|'''bonus''' physical damage}} equal to {{as|25|pdamage}} {{as|(+ 3% '''bonus''' health)}}, and {{as|80|pdamage}} {{as|(+ 10% '''bonus''' health)}} {{as|physical damage}} to other enemies in a 550-range cone in the direction of the primary target. {{WRtip|Ranged}} users deal 75% damage.",
				["cd"]			= "{{fd|1.75}}",
            },
		},
		["recipe"]			= {"Pickaxe", "Jaurim's Fist", "Ruby Crystal"},
		["buy"]				= 3000,
	},
	["Trinity Force"] = {
		["id"]				= 2244,
		["tier"]			= 3,
		["itemlimit"]		= "Spellblade",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 36,
			["ah"]				= 15,
			["as"]				= 35,
			["hp"]				= 333,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Spellblade",
               	["unique"]		= true,
               	["description"]	= "After using an ability, your next basic attack within 10 seconds deals {{as|'''bonus''' physical damage}} {{WRtip|on-hit}} equal to {{as|200% '''base''' AD}}.",
               	["description2"]= "The damage is reduced to 50% against structures.",
				["cd"]			= "{{fd|1.5}} (post-effect)",
            },
        	["pass2"]			= {
        		["name"]		= "Valor",
               	["unique"]		= true,
               	["description"]	= "Basic attacks {{WRtip|on-hit}} grant {{as|{{rd|20|10}} '''bonus''' move speed}} for 2 seconds.",
            },
		},
		["recipe"]			= {"Hearthbound Axe", "Sheen", "Phage"},
		["buy"]				= 3333,
	},
	["Unending Despair"] = {
		["id"]				= 2803,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["armor"]			= 45,
			["hp"]				= 200,
			["mr"]				= 45,
		},
		["effects"]			= {
        	["pass"] = {   
                ["name"]        = "Anguish",
                ["unique"]      = true,
                ["description"] = "Every 4 seconds in champion combat, you sap nearby enemy champions, dealing {{as|magic damage}} equal to {{as|3% of your '''bonus''' health}} and {{WRtip|heal|healing}} for 250% of the {{tt|post-mitigation|Damage calculated after modifiers}} damage dealt.",
            },
		},
		["recipe"]			= {"Chain Vest", "Negatron Cloak", "Ruby Crystal"},
		["buy"]				= 3000,
	},
	["Vampiric Scepter"] = {
		["id"]				= 2221,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 20,
			["lifesteal"] 		= 8,
		},
		["recipe"]			= {"Long Sword"},
		["buy"]				= 1200,
	},
	["Verdant Barrier"] = {
		["id"]				= 2140,
		["tier"]			= 2,
		["itemlimit"]		= "Annul",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= true,
		},
		["stats"]			= {
			["ap"]				= 40,
			["mr"]				= 25,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Annul",
               	["unique"]		= true,
               	["description"]	= "Grants a {{WRtip|spell shield}} that blocks the next enemy champion ability.",
				["cd"]			= "65",
			},
		},
		["recipe"]			= {"Amplifying Tome", "Null-Magic Mantle"},
		["buy"]				= 1600,
	},
	["Void Amethyst"] = {
		["id"]				= 2129,
		["tier"]			= 2,
		["itemlimit"]		= "Anti-magic resist",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
		},
		["stats"]			= {
			["ap"]				= 20,
			["mpen"]			= 10,
		},
		["recipe"]			= {"Amplifying Tome"},
		["buy"]				= 1000,
		["builds"]			= {"Void Staff", "Cryptbloom"},
	},
	["Void Staff"] = {
		["id"]				= 2144,
		["tier"]			= 3,
		["itemlimit"]		= "Anti-magic resist",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
		},
		["stats"]			= {
			["ap"]				= 95,
			["mpen"]  			= 40,
		},
		["recipe"]			= {"Needlessly Large Rod", "Void Amethyst"},
		["buy"]				= 3000,
	},
	["Warden's Mail"] = {
		["id"]				= 2323,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["armor"]			= 35,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "Cold Steel",
               	["unique"]		= true,
               	["description"]	= "When struck by a basic attack, {{WRtip|cripple}} the attacker's {{as|attack speed}} by 15% for {{fd|1.5}} seconds.",
            },
		},
		["recipe"]			= {"Cloth Armor"},
		["buy"]				= 1050,
	},
	["Warding Totem"] = {
		--["id"]				= ,
		["type"]			= {"Trinket"},
		["limit"]			= "warding,trinket",
		["effects"]			= {
        	["act"]			= {   
               	["description"]	= "Place an invisible ward that grants {{WRtip|sight}} of its surroundings for 90 seconds.",
               	["description2"]= "Quick-casting prioritizes placing wards in {{WRtip|brush}} you are within range of or walking towards.",
               	["cd"]			= "1",
               	["recharge"]	= "120",
               	["charges"]		= "2",
               	["range"]		= 500,
            },
        	["pass"]			= {
               	["unique"]		= true,
               	["description"]	= "After 11:00 elapse, the recharge time is reduced by 10 seconds.",
            },
		},
	},
	["Warmog's Armor"] = {
		["id"]				= 2344,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 20,
			["hp"]				= 700,
			["hp5"]				= 100,
		},
		["effects"]			= {
        	["pass"]			= {
               	["unique"]		= true,
               	["description"]	= "Grants {{sbc|Warmog's Heart}} if you have at least {{as|1250 '''bonus''' health}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Warmog's Heart",
               	["unique"]		= true,
               	["description"]	= "After 5 seconds without taking damage, you {{sti|Health regeneration|regenerate}} {{as|{{fd|3.5}}% '''maximum''' health}} every second.",
            },
        	["pass3"]			= {
        		["name"]		= "Blessed",
               	["unique"]		= true,
               	["description"]	= "Incoming {{WRtip|healing}}, {{WRtip|shielding}}, {{sti|health regeneration}}, and {{sti|vamp|drain}} effects are increased by 30%.",
            },
		},
		["recipe"]			= {"Giant's Belt", "Kindlegem"},
		["buy"]				= 2850,
	},
	["Winged Moonplate"] = {
		["id"]				= 2327,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["hp"]				= 150,
			["ms"]				= 4,
		},
		["recipe"]			= {"Ruby Crystal"},
		["buy"]				= 900,
	},
	["Winter's Approach"] = {
		["id"]				= 2355,
		["tier"]			= 3,
		["type"]			= {"Upgraded"},
		["itemlimit"]		= "Tear of the Goddess",
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= false,
		},
		["stats"]			= {
			["ah"]				= 15,
			["hp"]				= 500,
			["mana"]			= 500,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Awe",
               	["unique"]		= true,
               	["description"]	= "Grants {{as|'''bonus''' health}} equal to {{as|15% '''maximum''' mana}}. Refunds {{as|15% of mana spent}}.",
            },
        	["pass2"]			= {
        		["name"]		= "Mana Charge",
               	["unique"]		= true,
               	["description"]	= "Generates a charge every {{fd|3.3}} seconds, stacking up to 3 charges. Each basic attack {{WRtip|on-hit}}, mana expenditure, or taking damage from {{WRtip|champions|size=16px}}, epic {{WRtip|monsters}}, or {{WRtip|turrets}} consumes a charge and grants {{as|+30 max mana}}, stacking up to {{as|700 mana}}.",
            },
        	["pass3"]			= {
               	["description"]	= "Transforms into {{WRi|Fimbulwinter}} at {{as|+700 mana}}.",
            },
		},
		["recipe"]			= {"Tear of the Goddess", "Kindlegem", "Giant's Belt"},
		["buy"]				= 2600,
	},
    ["Whispering Circlet"] = {
        ["id"]                  = 2118,
        ["tier"]                = 3,
        ["type"]                = "=>Diadem of Songs",
        ["itemlimit"]           = "Tear of the Goddess",
        ["menu"] = {
            ["magic"]            = true,
        	["support"]         = true,
        },
        ["stats"] = {
            ["hp"]              = 200,
            ["hsp"]             = 6,
            ["mana"]            = 500,
            ["mp5"]             = 50,
        },
        ["effects"] = {
            ["pass"] = {
                ["name"]        = "Harmony",
                ["unique"]      = true,
                ["description"] = "Grants {{as|heal and shield power}} equal to {{as|{{fd|0.25}}% '''maximum''' mana}}.  Refunds {{as|25% of mana spent}}.",
            },
            ["pass2"] = {
                ["name"]        = "Mana Charge",
                ["unique"]      = true,
               	["description"]	= "Generates a charge every {{fd|3.3}} seconds, up to 3 charges. Each mana expenditure consumes a charge and grants {{as|+14 mana}}, stacking up to {{as|700 mana}}.",
            },
            ["pass3"] = {
                ["description"] = "Transforms into {{WRi|Diadem of Songs}} at {{as|700 '''bonus''' mana}}.",
            },
        },
        ["recipe"]              = {"Tear of the Goddess", "Forbidden Idol", "Ruby Crystal"},
        ["buy"]                 = 2400,
    },
	["Wit's End"] = {
		["id"]				= 2266,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 50,
			["mr"]				= 45,
			["tenacity"]		= 20,
		},
		["effects"]			= {
        	["pass"]			= {   
        		["name"]		= "At Wit's End",
               	["unique"]		= true,
               	["description"]	= "Your basic attacks deal {{as|40 '''bonus''' magic damage}} {{WRtip|on-hit}}."
            },
		},
		["recipe"]			= {"Recurve Bow", "Negatron Cloak", "Dagger"},
		["buy"]				= 2800
	},
	["Yordle Trap"] = {
		["id"]				= 2374,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 15,
			["armor"]			= 20,
			["mr"]				= 20,
			["hp"]				= 200,
		},
		["effects"]			= {
        	["pass"]			= {
        	["name"]		= "Catcher",
               	["unique"]		= true,
               	["description"]	= "Upon {{WRtip|slowing}} or {{WRtip|immobilize|immobilizing}} an enemy {{WRtip|champion}}, you become ''empowered'' for {{rd|8|4}} seconds, gaining {{as|{{sti|ms|icononly=true}} 20 '''bonus''' move speed}}. While ''empowered'', you and nearby allied champions gain {{as|{{rd|30%|20%}} attack speed}}. If an enemy {{WRtip|champion}} dies while ''empowered'', you gain {{g|20 '''bonus''' gold|wr=true}}.",
            },
		},
		["recipe"]			= {"Kindlegem", "Cloth Armor", "Null-Magic Mantle"},
		["buy"]				= 2400,
	},
	["Youmuu's Ghostblade"] = {
		["id"]				= 2255,
		["tier"]			= 3,
		["itemlimit"]		= "Momentum",
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["ah"]				= 15,
			["armpenflat"]		= 15,
			["ms"]				= 4,
		},
		["effects"]			= {
        	["pass"]			= {
        		["name"]		= "Momentum",
               	["unique"]		= true,
               	["description"]	= "Gain {{as|{{rd|30|20}} movement speed}} out of combat.",
            },
		},
		["recipe"]			= {"Serrated Dirk", "Caulfield's Warhammer"},
		["buy"]				= 2900,
	},
	["Yun Tal Wildarrows"] = {
		["id"]				= 2238,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["ad"]				= 55,
			["as"]				= 35,
			["crit"]			= 0,
		},
		["effects"]			= {
            ["pass"] = {
                ["name"]        = "Practice Makes Lethal",
                ["unique"]      = true,
                ["description"] = "Basic attacks {{WRtip|on-attack}} grant {{as|{{rd|{{fd|0.4}}%|{{fd|0.2}}%}} critical strike chance}} permanently, stacking up to {{rd|63|125}} times (capped at {{as|25% critical strike chance}}).",
            },
            ["pass2"] = {
                ["name"]        = "Flurry",
                ["unique"]      = true,
                ["description"] = "Launching a basic attack against an enemy champion grants you {{as|35% '''bonus''' attack speed}} for 6 seconds (25 second cooldown, reduced by 1 second {{WRtip|on-hit}} and 2 seconds if the attack {{WRtip|critical strike|critically strikes}}).",
            },
        },
		["recipe"]			= {"Kircheis Shard", "B. F. Sword"},
		["buy"]				= 3000,
	},
	["Zeal"] = {
		["id"]				= 2222,
		["tier"]			= 2,
		["menu"]			= {
			["physical"]		= true,
			["magical"]			= false,
			["defense"]			= false,
			["support"]			= false,
		},
		["stats"]			= {
			["as"]				= 15,
			["crit"]			= 15,
			["ms"]				= 4,
		},
		["recipe"]			= {"Brawler's Gloves", "Dagger"},
		["buy"]				= 1400,
	},
	["Zeke's Convergence"] = {
		["id"]				= 2372,
		["tier"]			= 3,
		["menu"]			= {
			["physical"]		= false,
			["magical"]			= false,
			["defense"]			= true,
			["support"]			= true,
		},
		["stats"]			= {
			["ah"]				= 10,
			["armor"]			= 25,
			["mr"]				= 25,
			["hp"]				= 300,
		},
		["effects"]			= {
			["pass"]			= {
        		["name"]		= "Converge",
               	["unique"]		= true,
               	["description"]	= "{{as|+10 Ultimate haste}}",
            },
        	["pass2"]			= {
        		["name"]		= "Frostfire Tempest",
               	["unique"]		= true,
               	["description"]	= "Casting your ultimate ability will create an aura around you that lasts for 5s. if an enemy is within its range of {{WRtip|cr|icononly=true}} 350 units, the aura will summon a storm that damage nearby enemies within, dealing {{as|150 magic damage}} every {{fd|0.5}} seconds over 5 seconds and {{WRtip|slow|slowing}} them by 30%.",
				["cd"]			= "30 (on-cast)",
            },
		},
		["recipe"]			= {"Kindlegem", "Cloth Armor", "Null-Magic Mantle"},
		["buy"]				= 2400,
	},
    ["Zhonya's Hourglass"] = {
        ["id"]                  = 2386,
        ["tier"]                = 3,
        ["itemlimit"]           = "Active",
        ["menu"]			= {
			["physical"]		= false,
			["magical"]			= true,
			["defense"]			= true,
			["support"]			= false,
		},
        ["stats"] = {
            ["ap"]              = 110,
            ["armor"]           = 40,
        },
        ["effects"] = {
        	["act"]				= {   
        		["name"]		= "Stasis",
               	["unique"]		= true,
               	["description"]	= "Enter {{WRtip|stasis}} for {{fd|2.5}} seconds.",
               	["description2"]= "{{sbc|Stasis:}} {{tip data/Wr stasis|pst2|description}}",
				["cd"]			= "90",
            },
        },
        ["recipe"]              = {"Needlessly Large Rod", "Seeker's Armguard"},
        ["buy"]                 = 3300,
    },
}
-- </pre>