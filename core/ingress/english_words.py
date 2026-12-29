"""Words that English messages of travelers are made of, to tell them from other languages and from Arabic in Latin letters.

The names of places and dishes are not here: they come from the records and the lexicons.
"""

import re

ENGLISH_WORDS = frozenset("""
a abandoned able ablution about above abroad absolutely accent accept accessible accident accommodate account accreditation accurate acre across act action
active activities activity adapter add address admission adult adventure adventurous advice advise aerial afford affordable afraid after afternoon aftershave
afterwards again against age aggressive agree agricultural aid aids air airbnb airfare airline airplane airport airsoft aisle alarm alawite album alcohol
alcoholic alive all allergic allergy alley allow allowance allowed almond almost alone along alphabet already also altar alternative although altitude
aluminium always am amber ambulance american ammunition amount amulet an ancestors ancestry anchor ancient and angle angry animal ankle anniversary annual
anonymous another answer antacid antibiotic antihistamine antique anxiety anxious any anybody anymore anyone anywhere apart apartment apologize apology appear
appetite appetizer apple application apply appointment appreciate appropriate apps apricot april aqueduct arab arabic aramaic arch archaeological
archaeologist archaeology archbishop architect architectural architecture archive are area arent argue arm armed armenian armor armored arms army aromatic
around arrange arrangement arrest arrested arrival arrive arrived art artichoke artisan artist as ask asked asleep aspirin assassin assistance assistant
asthma astronomy asylum at ate athlete atm atmosphere attack attacked attempt attend attention attitude attraction auction audience audio august aunt
australian authentic author authorities authority automatic autumn available avenue average avoid awake away awesome awful axe ayyubid babies baby back
backpack backpacker backup backyard bacon bad badge badly bag baggage bagpipe bags bake baked bakery balance balcony ball ballet balloon bananas band bandage
bank banknote banned banner baptism bar barbecue barbed barber barefoot bargain barley barrel barrier bars base basement basic basilica basin basket bath
bathroom batteries battery battle battlefield bazaar be beach beads beans bear beard beast beat beaten beautifully because become bed bedroom beds bee beef
been beer bees beetroot before beggar begin beginner behave behavior behaviour behind being believe bell belly belong below belt bench benches benefit berries
beside best better between beverage beyond bible bicycle big biggest bike bikini bill bin binoculars biodiversity biography bird birth birthday biscuit bishop
bit bite bitten blacksmith blanket blast bleach blind blister block blockade blocked blog blogger blood blossom blouse board boat body boil boiled bomb bombed
bone bonfire book booked bookstore booth border bored born borrow boss both bother bottle bottled bottom boulevard bow bowl box boxes boy boycott boys
bracelet braces brackish brain branch branches brand brass brave bread break breakdown breakfast breastfeed breath breathe breeze brewery bribe brick bride
bridge brief briefcase bring british broadcast brochure broke broken bronze broom broth brother bruise brush bucket budget buffet bug bugs build builder built
bulb bullet bulletproof bump bumpy bunk bureau bureaucracy burial burn burned burnt bus buses bush busy but butcher butter butterfly button buy by bye
byzantine cab cabin cable cactus cafeteria cage cake calendar call called calligraphy calm calorie came camel camera camp campaign campfire campsite campus
can canadian canal cancel canceled cancellation cancelled cancer candle candy canned cannot canoe cant canyon cap capacity cape capital captain capture car
caravan carbon card cardamom care career caretaker cargo carnival carols carpenter carpet carriage carrier carrot carry cars cart carve carved case cash
casino castle casual casualties casualty cat catacomb catch cathedral catholic cattle cauliflower cause caution cave cavern cease ceasefire celebrate
celebration celebrity celiac cell cellar cello cemeteries cemetery census center centimeters central centre centuries century ceramic cereal ceremonies
ceremony certain certificate certified chain chair chalk challenge chamber chameleon champagne championship chance chandelier change changed channel chaos
chapel character charcoal charge charger chariot charity charm charter chase chat cheap cheapest cheat cheated check checkpoint cheek cheer cheese chef
chemical chemist cherries cherry chess chest chicken chickpea chief child childhood children chili chimney chin chinese chocolate choice choir cholera choose
christian christmas chronic church churches cinema cinnamon circle circus cistern citadel cities citizen citizenship city civil civilian civilization claim
class classes classic classical classroom clay clean cleaner clear clergy clerk clever client cliff climb clinic clock close closed closest closure cloth
clothes cloud cloudy club clue coach coal coast coastline coat cobbler cockroach cockroaches cocktail coconut code coeliac coffee coin cold collapse collapsed
collect collection collector college colonial colony color colour column comb combat combine come comedy comet comfort comfortable comic commercial commission
commitment common communion communities community commute companion company compare compass compensation competition complain complaint complete complex
complicated compulsory computer concert condition conditioner condoms conference confirm confirmation confiscate confiscated conflict confused congress
connect connected connection conquest conscious conservation conservative consider constipation construction consul consular consulate contact contagious
contain contaminated contest continue contract control convent conversation conversion convert cook cooked cooker cookies cool cooler copper copy coral corn
corner corpse correct correspondent corridor corrupt corruption cosmetics cost costume cot cotton cough could couldnt council count counter counterfeit
countries country countryside coup couple courier course court courtesy courtyard cousin cover coverage covid cows cradle craft craftsman craftsmen cramps
crash crashed crater crazy cream create creative creatures credit crescent crew cricket crime criminal crisis crop cross crossed crossroads crowd crowded
crown cruel cruise crusade crusader crushed cry crypt crypto cucumber cuisine cult cultural culture cuneiform cup curator curb cure curfew currencies current
curry curtain custody custom customer cut cutlery cyber cycle cyclist cypress dad dagger daily dairy dam damage damaged dance dancers danger dangerous dare
dark data date daughter dawn day days dead deadline deaf deal dealer dear dearly death debit debt decaf december decent decide decision deck declaration
declare decline decorate decoration deep deer defence defense degree dehydrated dehydration delay delayed delegation deliver delivered delivery demand
demolished demonstration dentist deodorant depart departed department departure depend dependent deportation deported deposit depressed depth descendants
describe desert deserve design designer desk dessert destroyed destruction detail detailed detained detention detergent detour develop development device
devil dew diabetes diabetic diagonal dialect diameter diamond diaper diarrhea diarrhoea diary diaspora dice did didnt die died diesel diet dietary differ
different difficult dig digital dignity dimension dine dinner dinosaur diploma diplomat diplomatic direct direction director dirt dirty disability disabled
disagree disappointed disaster discount discover discovered discrimination discuss disease dish dishes disinfectant dislocated display dispute distance
distant distinct district disturb dive divers diverse divide divorce divorced dizzy dna do dock doctor document documentary does doesnt dog doing dollar
dolphin dome domestic donate donation done donkey donor dont door doorbell dorm dormitories dormitory double doubt dough down downhill download downtown dowry
drainage drama drank draw dream dress dressed drill drink drinkable drive driven driver drone drop drove drown drowned drug drum drunk druze dry dryer dubbed
duck dug dull dumb dune dungeon durable dust dusty duties duty dye dying dynasty each eagle ear earache earlier early earn earplugs earth earthquake easily
east easter easy eat economic economy eczema edge edition editor education effect effective efficient effort egg eggplant eggs eid eight either elder elderly
elect election electric electrical electrician electricity electronic elegant elephant elevation elevator else email embarrassed embassies embassy embroidered
embroidery emergencies emergency emigrate emigration emperor empire employ employee employer employment empty encourage end ends enemy energy engagement
engine engineer english engraved enjoy enjoyable enormous enough enroll ensure enter entertainment enthusiast entire entrance entry envelope environment
epidemic epilepsy epileptic equal equality equipment era error escape escort essential estate estimate ethical ethnic ethnicity etiquette euro evacuate
evacuated evacuation even event every everybody everyday everyone everywhere evidence evil exact exactly exam example excavate excavated excavation excellent
except exception excessive exchange excited excluded excursion excuse executed exercise exhausted exhibit exhibition exile exist exit exotic expat expect
expedition expense expensive experience experienced expert expired expiry explain explained explode exploded explore explorer explosion explosive export
express expression extend extension extra extreme extremely eye eyelid eyes fabric face facial facilities facility fact factories factory failed faint fainted
fair faith fake falcon falconry fall fallen fame families family famous fan fans far fare farm farmer farmhouse fashion fast fat fatal fate father fault
faulty favorite favourite fax fear feast feature february fee feed feedback feel fees feet fell felt female feminine fence ferries ferry fertile festival
fever few fi fiance fiancee fiber fiddle field fifty fig fight fighter figs figure file filigree fill film filter filtered final finance financial find fine
finest finger fingerprint finish finished fire firearm firefighter fireplace firework firm first fish fisherman fishermen fit five fix fixed flag flame
flamingo flash flat flatbread flavor flavour flea fled flee flew flexible float flood flooded floor flour flower flu fluent fluently flute fly foam focus fog
foggy fold folk folklore follow followed food fool foot football footbridge footpath for forbidden force forecast foreign foreigner forest forge forged forget
forgot forgotten fork form formal formalities former fort fortification fortress fortresses fortune forum forward fossil found foundation founded founder
fountain four fox foxes fragile frame frankincense fraud free freedom freeze french frequent frequently fresco frescoes fresh friday fried friend friendly
friendship frog from front frontier frontline frost frozen fruit frustrated fuel full fun functional fundraiser funeral funny fur furnished furniture fuse
future galleries gallery gallon game gap garage garbage garden gardener garlic gas gasoline gastronomy gate gather gave gay gazelle gear gems gender genealogy
general generation generator generous genocide genre gentle genuine geography geological geology geothermal german germs gesture get gets ghost giant gift
gifted ginger giraffe girl girlfriend give given glacier glad glass glassblower glasses global glove glue gluten go goal goat god goddess goes going gold
golden goldsmith golf gone good gorge gorgeous gospel gossip got gothic gotten government governor governorate gown gps graduate graduation graffiti grain
gram grand grandchildren granddaughter grandfather grandma grandmother grandpa grandparents grandson grape grapevine grass grave graveyard gravity grease
great greedy greek greet grenade grey grief grill grilled grocer groceries grocery groom grotto grottoes ground group grow growth guarantee guard guess guest
guidance guide guidebook guided guideline guilty guitar gulf gum gun guns guy gym gymnasium gypsy habit had hadnt haggle hair haircut hairdresser hairdryer
halal half hallway hammer hand handbag handicraft handkerchief handle handmade handshake handy hang happen happened happy harassed harassment harbor harbour
hard hardly hardware harmony harp harsh harvest has hasnt hat hate have havent hazard hazardous he head headache headquarters headscarf headscarves heal
health healthy hear heard heart heat heated heater heatstroke heatwave heaven heavily heavy hedgehog heel heir helicopter hello helmet help helped hepatitis
her herb herbal here hermit hero heroes herself hes hesitate hey hi hibiscus hidden hide high highest highland highway hijab hijack hike hiker hill hilltop
him himself hire hired his historian historic historical history hitchhike hitchhiker hobbies hobby hockey hold holder hole holiday holy home homeland
homemade homesick homestay homosexual honest honey honeymoon honor honour hook hookah hop hope horn horrible horror horse horseback hose hospital hospitality
host hosted hostel hot hotel hour hourly house household how hows hug huge human humanitarian humid humidity humor hundred hunger hungry hunt hunter hurry
hurt husband hut hygiene hygienic i ibuprofen ice iceberg icon iconic id idea identify identity if ignore ill illegal illnesses im image imagine immigrant
immigration immunization impact impolite import important imported impossible impressive improve improved in incense inch incident include included inclusive
income incorrect increase incredible independence independent index indian indigestion individual indoor industrial industry inexpensive infant infected
infection inflation influence influencer info inform informal information ingredient inhabitants inhabited inhaler initial inject injection injured injuries
injury ink inland inn inner innocent inns inscription insect insecure inside inspect inspection inspired instagram instance instant instantly instead
institute instruction instructor instrument insulin insult insurance insured intelligence intense interest interested interior intermediate internal
international internet interpret interpreter interrogation intersection interview into intolerance intolerant introduce introduction invade invaded invasion
invest investment investor invisible invitation invite invited invoice involved iranian iraqi iris iron irrigation is islamic island isnt isolated issue it
italian itch itchy item itineraries itinerary its itself ive ivory jacket jail jam january japanese jar jars jasmine jaw jazz jealous jeans jeep jellyfish
jetlag jewel jeweler jeweller jewellery jewelry jewish jihad job jobs join joint joke jordanian journal journalism journalist journey joy judge juice july
jump june jungle junk just justice karaoke karate kayak keep kept kettle key keyboard keychain keys kick kid kidnapped kidney kids kill killed kilo kilogram
kilometer kilometre kind kindergarten king kingdom kiosk kiss kit kitchen kitchenette kite kitten km knee knew knife knit knives knock knot know knowledge
known kosher kurdish label labor laboratory labour lace lack lactose ladder ladies lady lagoon lake lakeside lamb lamp land landed landlord landmark landmine
landscape landslide lane language lantern laptop large largest laser last late later latest latte laugh launch laundromat laundry lavender law lawn laws
lawyer layer layover lazy lead leader leaf leaflet league leak lean learn learned learner least leather leave lebanese lecture ledger left leftover leg legal
legend legs lemon lemonade lend lens lenses lentil leopard lesbian less lesson let lets letter lettuce level lgbt liberation librarian libraries library lice
licence license licensed lid lie lied life lifeguard lifestyle lifetime lift light lighter lighthouse like likely limestone limit limitations limited line
linen link linked lion lip lips lipstick liquid liquor lira list listen listened literature litter little live lively liver livestock lizard load loan lobby
local location lock locked locker locksmith lodge log logistics lonely long longest look looked loom loose loot looted lord lose lost lot lotion lots lottery
loud lounge love lovely lovers low lower loyal luck luckily luggage lunch lunches lunchtime lung luxurious luxury lyrics machine machinery madam made magazine
magic magnet magnificent mail mailbox mainland mainly major majority make makeup malaria male mall malnutrition mamluk mammals man manage manager mandatory
mango mangoes manicure mankind manner mansion manual manufacture manufacturer manuscript many map marathon marble march marijuana marina marine mark market
marriage married marry martial martyr marvelous mask mass massacre massage master mat match matcha matches material maternity mathematics mattress mature
mausoleum maximum may maybe mayor me meadow meal mean meant measles measure meat mechanic medal media medical medication medicinal medicine medieval
meditation medium meet melon melt members membership memorial memories memory men mental mention mentioned menu merchandise merchant mercy merge mess message
messy met metal meteor meter method metre microwave middle middleman midwife might migraine migrant migration migratory mild miles military militia milk mill
millet minaret mind mine mineral miniature minibus minibuses minimal minimum minister ministries ministry minor minorities minority mint minus minute miracle
mirror miscarriage mislead miss missile missionary mistake mistaken mix mixed mixture mob mobile mobility mode model modem moderate modern modest modesty
moisture mold mom moment monarchy monasteries monastery monastic monday money monk monkey monsoon month monthly monument mood moon moped moral more mortar
mosaic mosque mosquito mosquitoes most motel moth mother motion motorbike motorcycle motorway mountain mountainous mouse moustache mouth move movement movie
much mud muddy muffin mugged mulberry mule multiple mum mummies mummy mural murder murdered muscle museum mushroom music musical musician muslim must mutton
my myself mystery myth mythology nail naked name nanny nap napkin narrow nation national nationalities nationality nationwide native natural nature nausea
nauseous navigation navy near nearby nearest nearly neat necessary neck necklace need needed needle negative neglected negotiate negotiation neighbor
neighborhood neighborly neighbour neighbourhood neither nerve nervous nest net nets network neutral never new newborn newlyweds news newspaper next nice night
nightclub nightlife nightmare nine no noble nobody noise noisy nomad nomadic nominated none nonstop noodle noon nor noria normal north northeast northeastern
northwest northwestern nose nosebleed not note notebook notice notify novel november now nowhere nuclear nudity numb number numerous nun nuns nurse nursery
nutrition nuts oak oases oasis oath oats obelisk obey object obligatory observatory observe obsidian obstacle obtain obvious occasion occupation occupied
occur ocean october octopus odd of off offend offended offense offensive offer offered office officer official offline offroad often oil oils ointment ok okay
old oldest olive omelette on once one onion online only onto onward opal open opened opera operate operation operator opinion opponent opportunities
opportunity opposite opposition optician option optional or oral orange orchard orchestra orchid order ordinary organ organic organisation organise
organization organize organized organizer oriental orientation origin original ornament orphan orphanage orthodox ostrich other ottoman our ours ourselves out
outage outbreak outdoor outer outfit outlet outline outlook outside outskirts oven over overcharge overcharged overcrowded overland overlook overpriced
overseas overstay overstayed overview owl own owned owner ownership oxygen oyster pace pack package packed paddle padlock pagan page paid pain painkiller
paint painted painter pair palace pale palm palpitations pan pancake panel panic panorama panoramic pants paper papyrus parade parasite parasol parcel pardon
parent park parked parliament parrot parsley part particular particularly parties partly partner partridge party pass passage passed passenger passion
passport password past pasta paste pastries pastry pasture path patience patient patriarch patrol pattern pause pavement pay payments peace peach peaches
peacock peak peanut pear pearl peas pedestrian peel pen penalties penalty pencil penicillin peninsula pension people pepper percent perfect perform
performance performers perfume perhaps period permanent permission permit permitted persecuted persecution persian person personal personality pest pesticide
pet petition petrol petroleum pets pharmacies pharmacist pharmacy phase phenomenon phone phonetic photo photocopy photograph photographed photographer
photography photojournalist phrase physical physician physiotherapy pianist piano pick pickle pickled pickpocket pickup picnic picture pie piece pig pigeon
pigs pilgrim pilgrimage pill pillow pilot pin pine pineapple pink pipe pirate pistachio pistol pitch pizza pizzeria placard place plague plain plan plane
planet planetarium planned plant plaster plastic plate plateau platform play player playground pleasant please pleasure plenty plug plum plumber plural
pneumonia pocket podcast poem poet poetry point poison poisoned poisonous poles police policeman policemen policies policy polio polite politely political
politician politics pollen polluted pollution pomegranate pond pony pool poor poorly pop popcorn poppy popular populated population porcelain porch pork port
portable porter portion portrait position positive possession possibilities possibility possible possibly post postage postal postcard poster postpone
postponed pot potable potato potatoes potter pottery poultry pound pour poverty powder power powered practical practice pram prawn pray prayed prayer preach
precautions precious precipitation precise predict prefer preferable preferably preference preferred pregnancy pregnant prehistoric prejudice prepaid
preparation prepare prepared prescription presence present presentation preservation preserve preserved president press pressure prestigious pretend prettiest
pretty prevent prevention previous price priced pricey pride priest primary prince princess principal print printed printer prior priorities priority prison
prisoner privacy private privately prize probable probably problem procedure process procession produce produced producer product production profession
professional professor profile program programme progress prohibited project promenade promise promised promote promotion pronounce pronounced pronunciation
proof propaganda proper properly properties property prophet proposal propose prostitute prostitution protect protected protection protein protest protestant
protester proud prove provide provided provider province provisions pub public publication publicly publish published pubs pull pulse pump pumpkin puncture
punctured punish punished punishment puppet puppies puppy purchase purchased pure purification purifier purple purpose purse push pushchair put puzzle pyramid
quail quake qualified quality quantity quarantine quarrel quarries quarry quarters quay queen question queue quick quicker quickest quickly quiet quilt quit
quite quiz quota quote rabbi rabbit rabies race racism racist rack radiation radio raft raid railroad railway rain rainbow raincoat rainfall rainy raise
raisins ramadan ramp ran ranch random range rape raped rapid rare rarely rash rate rather ration rats raw razor reach reached react reaction reader ready real
realise realistic reality realize really rear reason reasonable reasonably rebuild rebuilt receipt receive received recent recently reception recharge recipe
recite recognize recognized recommend recommendation recommended reconstruct reconstructed reconstruction record recorded recover recovered recovery
recreation recycle recycled red reduce reduction reef reference reflect reflection refrigerator refuge refugee refund refundable refunded refusal refuse
refused regard regime region regional register registered registration regret regular regularly regulation reign reject rejected relate related relation
relationship relative relatively relax relaxed release released relevant reliable relic relief religion religious remain remained remarkable remedies remedy
remember remind reminder remote remove removed renaissance rename renew renewal renewed renovate renovated renovation rent rental reopen reopened repair
repaired repatriation repeat repeated repeatedly repellent replace replaced replacement replica reply report reported reporter represent representative
reptile republic reputable reputation request requested require required requirement rescue rescued research researcher reservation reserve reserved reservoir
residence residency resident residential resist resistance resolution resort resource respect respected respectfully response responsibilities responsibility
responsible rest rested restoration restore restored restrict restricted restriction restroom result resume resumed retail retired retirement retreat return
returned reunion reunite reveal revenge review revolution revolutionary reward rhythm rib ribs rice rich rickshaw rid ridden ride rider ridge ridiculous rifle
right ring riot ripe rise risk risky ritual rival river riverbank riverside road roast roasted rob robbed robber robberies robbery robe robot rock rocket
rocky rode role roll roman romance romantic roof rooftop room root rope rose rotten rough roughly round roundabout route routine row royal royalty rubber
rubbish rucksack rug rugs ruin ruined rule ruler rumor rumour run rural rush russian rust rusty sabotage sack sacred sacrifice sad saddle sadly safari safe
safeguard safely safer safest safety saffron sage said sail sailor saint salad salaries salary sale salon salt salted salty salvation same sample sanctions
sanctuary sand sandal sandstone sandstorm sandwich sandwiches sandy sanitary sanitizer sarcophagus satellite satisfied saturday sauce sauna sausage save saved
savory saw say says scale scallop scam scammed scammer scan scanner scar scarce scared scarf scarves scary scattered scene scenery scenic scent schedule
scheduled scholar scholarship school science scientific scientist scissors scooter score scorpion scratch screen screw screwdriver script scripture scroll
sculptor sculpture sea seafood seafront seal sealed seaport search searched seaside season seasonal seat seatbelt seated secluded second secondhand secret
secretary sect section secular secure secured securely security sediment see seed seek seem seen sees segregated segregation seizure select selected selection
self selfie sell seller semester seminar send senior sense sensitive sensitivity sentence separate separated separately separation september sequel series
serious sermon servant serve served server service sesame session set settle settled settlement settlers seven seventeenth several severe severely sew sewage
sex sexual shade shaded shadow shake shall shallow shame shampoo shape shaped share shared shark sharp shattered shave shaved shaver shawl she sheep sheepskin
sheet shelf shell shelter shelves shepherd shes shield shift shine shiny ship shipment shipped shipwreck shirt shisha shock shoe shoelaces shoemaker shook
shoot shop shopkeeper shore shoreline short shortage shortcut shorter shortest shot should shoulder shouldnt shout shovel show showed shower shown shrimp
shrine shrink shut shutter shuttle shy sick sides sidewalk siege sight sign signal signature signed significance significant silence silent silk silver
silversmith sim similar simple simply since sincere sing singer single sink sir siren sister sit site situated situation six size skate skateboard skeleton
sketch ski skies skill skilled skin skip skipped skirt skull sky skyline slang slaughter slaughtered slave slavery sleep sleeper sleeve slept slice slide
slightly slim slip slipped slippers slippery slope slot slow slowly small smallest smart smartphone smell smile smoke smoked smoker smooth smoothie smuggle
smuggled smugglers snack snail snake snakebite sneakers sneeze sniper snore snorkel snow snowboard snowfall snowstorm snowy so soaked soap soccer social
societies society sock socket sofa soft soften softly software soil solar sold soldier sole solid solo solution solve some somebody someday someone sometime
somewhat somewhere son song soon sore sorrow sorry sort soul sound soup sour source south southeast southeastern southernmost southwest southwestern souvenir
sovereign soy spa space spacious spanish spare spas speak speaker special specialist speciality specialties specialty species specific spectacular speech
speed spell spelled spend spent spice spiced spicy spider spill spilled spin spinach spine spiral spirit spiritual spit splendid split spoil spoiled spoke
spoken sponge sponsor sponsored sponsorship spoon sport spot spotted spouse sprained spray spread spy squad square squat squid stabbed stability stable
stadium staff stage stain stained stair stairway stall stamp stamped stand standard star stare start started startup state statement station stationery
statistics statue status stay stayed steady steak steal steam steel steep steeper stem step stepfather stepmother sterile stew stewed stick sticker sticky
stiff still sting stir stitch stitches stock stole stolen stomach stomachache stone stonework stony stood stool stop stopover stopped storage store stored
stories storm stormy story storyteller stove strange stranger strap strategic strategy straw strawberries strawberry stray stream street strength stress
stressed stretch stretcher strict stricter strictly strike strip stroke stroll stroller strong strongest strongly structure struggle stubborn stuck student
studied studies studio study stuff stuffed stuffy stung stupid style subject submarine submit subscribe subscription subtitle suburb subway succeed success
successfully such sudden suddenly suffer suffered sufficient sugar sugary suggest suggested suggestion suicide suit suitable suitcase suite sultan sum summary
summer summit sun sunbathe sunblock sunburn sunburned sunburnt sunday sunflower sunglasses sunny sunrise sunscreen sunset sunshine sunstroke super superb
superior supermarket superstition supper supplies supply support supported supporter suppose supposed surcharge sure surely surf surface surgeon surgeries
surgery surname surprise surprised surprisingly surrender surround surrounded surveillance survey survival survive survived survivor suspect suspected
suspended suspicious sustainable swallow swallowed swamp swap swear sweat sweater sweep sweeper sweet sweetened sweeter swim swimmer swimsuit swing switch
switched swollen sword symbol symbolic sympathy symptom synagogue syndicate synthetic syrian syringe syrup system table tablecloth tablet taboo tail tailor
take takeaway taken takeoff takeover tale talent talk talked tall tallest tan tank tap tape taps target targeted tariff task taste tasted tasty tattoo tax
taxes taxi tea teach teacher team teapot tear technical technician technique technology teenage teenager teeth telecom telegram telephone telescope television
tell temperature temple temporarily temporary tempted tenant tend tender tennis tense tension tent term terminal terrace terraced terrain terrible terribly
terrific terrified territories territory terror terrorism terrorist test tested tetanus text textbook textile texture than thank that the theater theatre
theft their them theme then theory therapist therapy there thermal thermometer these they theyll theyre theyve thick thicker thief thieves thigh thin think
thinner third thirsty thirty this those though thousand thread threat threatened three thrill thriller throat throne through throughout throw thrown thumb
thunder thunderstorm thursday thyme tick ticket tide tidy tie tied ties tiger tight tile tiled till timber time timeline timetable tin tiny tip tips tire
tired tissue title to toast tobacco today toddler toe toes toilet toiletries told tolerance tolerant tolerate toll tomato tomatoes tomb tombstone tomorrow
tone tongue tonic tonsillitis too took tool tooth toothache toothbrush toothbrushes toothpaste topic torch torches torn tornado tortoise torture tortured
total touch touched tough tour tourism tourist touristic touristy tow toward towed towel tower town townhouse toxic toy toys trace track trade traded trader
tradition traditional traffic tragedy tragic trail train trained trainee trainer transaction transfer transferred transgender transit transition translate
translated translation translator transport transportation transported trap trapped trash trauma traumatic travel traveled traveler travelled traveller
traverse tray treasure treasury treat treated treatment treaty tree trek trekked trekker tremor trench trend trendy trial triangle tribal tribe tribute trick
tricked tricky tried tries trim trip triumph triumphal trolley troops tropical trouble troubled trousers trout truce truck true truffle truly trumpet trunk
trust trusted trustworthy truth try tube tuesday tuition tulip tummy tuna tune tunnel turban turkish turmeric turn turnip turquoise turtle tutor tweezers
twelve twenty twice twin twist twisted two tying type typed typhoid typical tyre ugly ulcer ultimate umayyad umbrella unable unacceptable unaccompanied
unattended unavailable unbelievable uncle uncomfortable uncommon unconscious uncovered undamaged under undercooked underground underneath understand
understood undertake underwater underwear undiscovered unemployed unemployment unesco unexpected unexploded unexplored unfair unfinished unforgettable
unfortunately unfriendly unhappy unhealthy uniform uninhabited union unique unit united unity universal universities university unknown unless unlicensed
unlikely unlimited unlock unlocked unmarked unmarried unnecessary unofficial unpack unpaid unpaved unpleasant unreliable unrest unsafe unsanitary unstable
unsuitable until untouched unusual unwell up update updated upgrade upgraded upload upper upset upside upstairs uptown urban urgent urgently urinal urinate
urine us usable usage use used user using usual utensils utilities utility vacancies vacancy vacant vacation vaccinate vaccinated vaccination vaccine vague
valet valid validity valley valuable value van vanilla vape varieties variety various vary vase vast vat vault vaulted vegan vegetable vegetarian vegetation
vehicle veil veiled velvet vendor venom venomous ventilation venue verandah verbal verdict verification verified verify version vertical very vessel vest
veteran veterinarian veterinary via vibrant victim victory videos view viewed viewpoint villa village villager vine vinegar vineyard vintage violate violation
violence violent violin viral virgin virtual virus viruses visa visibility visible vision visit visited visitor visual vital vitamin vlog vlogger vocabulary
voice void volcanic volcano volcanoes volleyball volt voltage volume volunteer vomit vomited vote voted voter voucher voyage vulnerable vulture wade wage
wagon waist wait waited waiter waitress wake walk walked walker wall walled wallet walnut want wanted war warehouse warfare warm warmer warmest warmth warn
warned warrior warship was wash washed washroom wasnt wasp waste wasted watch watched watches watchtower water waterfall waterfront watermelon waterproof
waterwheel wave wax way ways we weak wealth wealthy weapon wear weather weave weaver web website wednesday week weekday weekend weekly weighed weird welcome
welcomed welfare well went were werent west westerner westernmost wet wetland weve whale what whatever wheat wheel wheelchair when whenever where whereabouts
wherever whether which whichever while whip whiskey whisky whisper whistle who whoever whole wholesale wholesaler whom whose why wi wide widely wider widow
width wife wifi wig wild wildcat wildflower wildlife will win wind windmill window windscreen windshield windy wine winemaker wineries winery wing winner
winter wipes wire wisdom wise wish wished wishes witch with withdraw withdrawal withdrawn within without witnesses wives woke wolf wolves woman women wonder
wondered wont wood wooden woodwork woodworker wool woolen word wore work worked worker workshop world worldwide worm worn worried worries worry worse worship
worshipped worst worth worthwhile worthy would wouldnt wound wounded wrap wrapped wreath wreck wrist wristband write writer written wrong yacht yard yarn year
yearly yeast yelled yellow yes yesterday yet yoga yoghurt yogurt you youd youll young younger youngest your youre yourself youth youve zebra zinc zipper
zodiac zone zoo zoom zoos zucchini
""".split())
# Endings of English words that are not in the list: "sightseeing", "brightness"
_ENGLISH_ENDING_RE = re.compile(r"\w{3,}(?:ings?|ness|ful|less|ght|ghts|ously|ally)$")


def is_english_word(word: str) -> bool:
    """Whether a word in small letters is English. "lions" is, because "lion" is in the list."""
    is_plural = len(word) > 4 and word.endswith("s") and word[:-1] in ENGLISH_WORDS
    return word in ENGLISH_WORDS or is_plural or _ENGLISH_ENDING_RE.fullmatch(word) is not None
