"""Words that English messages of travelers are made of, to tell them from other languages and from Arabic in Latin letters.

The names of places and dishes are not here: they come from the records and the lexicons.
"""

import re

ENGLISH_WORDS = frozenset("""
a abandoned abaya abbasid able ablution about above abroad absolutely accent accept accessible accident accommodate according account accreditation accurate acre
across act action active activities activity actual adapter add address admission adult advance advantage adventure adventurous advice advise aerial afford
affordable afraid after afternoon aftershave afterwards again against age aggressive ago agree agreement agricultural ahead aid aids aim air airbnb airfare
airline airplane airport airsoft aisle alarm alawite album alcohol alcoholic algerian alike alive all allergic allergy alley allow allowance allowed almond
almost alone along alphabet already also altar alternative although altitude altogether aluminium always am amber ambulance american ammunition among amongst
amount amulet amuse an ancestors ancestry anchor ancient and angle angry animal ankle anniversary announce annoy annoying annual anonymous another answer
antacid antibiotic antihistamine antique anxiety anxious any anybody anyhow anymore anyone anything anytime anyway anywhere apart apartment apologize apology
apparent appear appetite appetizer apple application apply appointment appreciate approach appropriate apps apricot april aqueduct arab arabia arabian arabic
aramaic aramean arch archaeological archaeologist archaeology archbishop architect architectural architecture archive are area aren arent argue argument arise
arm armed armenian armor armored arms army aromatic around arrange arrangement arrest arrested arrival arrive arrived art artichoke artisan artist as ashamed
aside ask asked asleep aspirin assassin assistance assistant assume assyrian asthma astronomy asylum at ate athlete atm atmosphere attach attack attacked
attempt attend attention attitude attraction auction audience audio august aunt australian austrian authentic author authorities authority automatic autumn
available avenue average avoid awake award aware away awesome awful awkward axe ayyubid babies baby back background backpack backpacker backup backward
backyard bacon bad badge badly bag baggage bagpipe bags bake baked bakery balance balcony ball ballet balloon bananas band bandage bank banknote banned banner
baptism bar barbecue barbed barber bare barefoot barely bargain barley barrel barrier bars base basement basic basilica basin basis basket bath bathroom
batteries battery battle battlefield bazaar be beach beads beans bear beard beast beat beaten beautifully became because become bed bedouin bedroom beds bee
beef been beer bees beetroot before beg began beggar begin beginner begun behave behavior behaviour behind being belgian belief believe bell belly belong
below belt bench benches bend beneath benefit bent berries beside best better between beverage beyond bible bicycle big biggest bike bikini bill bin
binoculars biodiversity biography bird birth birthday biscuit bishop bit bite bitten bitter black blackout blacksmith blame blank blanket blast bleach bless
blew blind blister block blockade blocked blog blogger blood blossom blouse blow blown boar board boat body boil boiled bold bomb bombed bone bonfire book
booked bookstore booth border bore bored born borrow boss both bother bottle bottled bottom bought boulevard bound bow bowl box boxes boy boycott boys
bracelet braces brackish brain branch branches brand brass brave brazilian bread break breakdown breakfast breastfeed breath breathe breeze brewery bribe
brick bride bridge brief briefcase bright bring british broad broadcast brochure broke broken bronze broom broth brother brought brown bruise brunch brush
bucket budget buffet bug bugs build builder built bulb bullet bulletproof bump bumpy bunch bunk bureau bureaucracy burial burkini burn burned burnt burst bury bus
buses bush busy but butcher butter butterfly button buy by bye byzantine cab cabin cable cactus cafeteria cage cake calendar call called calligraphy calm
calorie came camel camera camp campaign campfire campsite campus can canaanite canadian canal cancel canceled cancellation cancelled cancer candle candy
canned cannot canoe cant canyon cap capable capacity cape capital captain capture car caravan carbon card cardamom care career careful careless caretaker
cargo carnival carols carpenter carpet carriage carrier carrot carry cars cart carve carved case cash casino castle casual casualties casualty cat catacomb
catch cathedral catholic cattle cauliflower cause caution cave cavern cease ceasefire celebrate celebration celebrity celiac cell cellar cello cemeteries
cemetery census center centimeters central centre centuries century ceramic cereal ceremonies ceremony certain certainly certificate certified chain chair
chalk challenge chamber chameleon champagne championship chance chandelier change changed channel chaos chapel character charcoal charge charger chariot
charity charm charter chase chat cheap cheapest cheat cheated check checkpoint cheek cheer cheese chef chemical chemist cherries cherry chess chest chicken
chickpea chief child childhood children chili chimney chin chinese chocolate choice choir cholera choose chose chosen christian christmas chronic church
churches cinema cinnamon circassian circle circus cistern citadel cities citizen citizenship city civil civilian civilization claim clash class classes
classic classical classroom clause clay clean cleaner clear clearly clergy clerk clever client cliff climb clinic clock close closed closely closest closure
cloth clothes cloud cloudy club clue coach coal coast coastline coat cobbler cockroach cockroaches cocktail coconut code coeliac coffee coin cold collapse
collapsed collect collection collector college colonial colony color colour column comb combat combine come comedy comet comfort comfortable comic command
commercial commission commitment common communion communities community commute companion company compare compass compensation competition complain complaint
complete completely complex complicated compulsory computer concern concerned concert conclude conclusion condition conditioner condoms conference confidence
confirm confirmation confiscate confiscated conflict confused congress connect connected connection conquest conscious conservation conservative consider
consist constant constipation construction consul consular consulate contact contagious contain contaminated content contest continue contract control
convenient convent conversation conversion convert cook cooked cooker cookies cool cooler copper copy coral core corn corner corpse correct correspondent
corridor corrupt corruption cosmetics cost costume cot cotton cough could couldnt council count counter counterfeit countries country countryside coup couple
courage courier course court courtesy courtyard cousin cover coverage covid cows crack cradle craft craftsman craftsmen cramps crash crashed crater crawl
crazy cream create creative creature credit crescent crew cricket crime criminal crisis crop cross crossed crossing crossroads crowd crowded crown cruel
cruise crusade crusader crushed cry crypt crypto cucumber cuisine cult cultural culture cuneiform cup curator curb cure curfew curious currencies currency
current curry curtain curve custody custom customer cut cutlery cyber cycle cyclist cypress dad dagger daily dairy dam damage damaged damask damp dance
dancers danger dangerous danish dare dark data date dated daughter dawn day days dead deadline deaf deal dealer dear dearly death debit debt decade decaf
december decent decide decision deck declaration declare decline decorate decoration decrease deep deer defeat defence defend defense degree dehydrated
dehydration delay delayed delegation deliver delivered delivery demand demolished demonstration dentist deodorant depart departed department departure depend
dependent deportation deported deposit depressed depth descendants describe desert deserve design designer desire desk dessert destroyed destruction detail
detailed detained detector detention detergent determine detour develop development device devil dew diabetes diabetic diagonal dialect diameter diamond
diaper diarrhea diarrhoea diary diaspora dice did didnt die died diesel diet dietary differ difference different difficult difficulty dig digital dignity
dimension dine dinner dinosaur dip diploma diplomat diplomatic direct direction directly director dirt dirty disability disabled disagree disappear
disappointed disaster discount discover discovered discrimination discuss discussion disease dish dishes disinfectant dislocated display dispute distance
distant distinct district disturb dive divers diverse divide divorce divorced dizzy dna do dock doctor document documentary does doesnt dog doing dollar
dolphin dome domestic donate donation done donkey donor dont door doorbell dorm dormitories dormitory double doubt dough down downhill download downtown dowry
dozen drag drainage drama drank draw drawn dream dress dressed drew drill drink drinkable drive driven driver drone drop drove drown drowned drug drum drunk
druze dry dryer dubbed duck dug dull dumb dune dungeon durable during dust dusty dutch duties duty dye dying dynasty each eager eagle ear earache earlier
early earn earplugs earth earthquake ease easily east easter eastern easy eat eaten economic economy eczema edge edition editor education effect effective
efficient effort egg eggplant eggs egyptian eid eight eighteen eighth eighty either elbow elder elderly eldest elect election electric electrical electrician
electricity electronic elegant element elephant elevation elevator eleven else elsewhere email embarrassed embassies embassy embroidered embroidery
emergencies emergency emigrate emigration emirati emperor empire employ employee employer employment empty encourage end ends enemy energy engagement engine
engineer english engraved enjoy enjoyable enormous enough enroll ensure enter entertainment enthusiast entire entrance entry envelope environment epidemic
epilepsy epileptic equal equality equally equipment era error escape escort especially essential estate estimate ethical ethnic ethnicity etiquette euro
evacuate evacuated evacuation even event eventually ever every everybody everyday everyone everything everywhere evidence evil exact exactly exam examine
example excavate excavated excavation excellent except exception excessive exchange excite excited excluded excursion excuse executed exercise exhausted
exhibit exhibition exile exist exit exotic expand expat expect expedition expense expensive experience experienced expert expired expiry explain explained
explode exploded explore explorer explosion explosive export express expression extend extension extra extreme extremely eye eyelid eyes fabric face facial
facilities facility fact factories factory fail failed failure faint fainted fair faith fake falcon falconry fall fallen false fame familiar families family
famous fan fans far fare farm farmer farmhouse farther fashion fast fasten fat fatal fate father fault faulty favor favorite favourite fax fear feast feature
february fee feed feedback feel fees feet fell felt female feminine fence ferries ferry fertile festival fetch fever few fewer fi fiance fiancee fiber fiddle
field fierce fifteen fifth fifty fig fight fighter figs figure file filigree fill film filter filtered final finally finance financial find fine finest finger
fingerprint finish finished fire firearm fired firefighter fireplace firework firm first fish fisherman fishermen fit five fix fixed flag flame flamingo flash
flat flatbread flavor flavour flea fled flee flew flexible flight float flood flooded floor flour flow flower flown flu fluent fluently flute fly foam focus
fog foggy fold folk folklore follow followed food fool foot football footbridge footpath for forbid forbidden force forecast foreign foreigner forest forever
forge forged forget forgive forgot forgotten fork form formal formalities former fort forth fortification fortress fortresses fortune forty forum forward
fossil fought found foundation founded founder fountain four fourteen fourth fox foxes fragile frame frankincense fraud free freedom freeze french frequent
frequently fresco frescoes fresh friday fried friend friendly friendship fright frighten frog from front frontier frontline frost froze frozen fruit
frustrated fuel full fully fun functional fundraiser funeral funny fur furnished furniture further fuse future gain galleries gallery gallon game gap garage
garbage garden gardener garlic gas gasoline gastronomy gate gather gave gay gazelle gear gems gender genealogy general generally generation generator generous
genocide genre gentle gently genuine geography geological geology geothermal german germs gesture get gets ghost giant gift gifted ginger giraffe girl
girlfriend give given glacier glad glance glass glassblower glasses global glove glue gluten go goal goat god goddess goes going gold golden goldsmith golf
gone good goodbye gorge gorgeous gospel gossip got gothic gotten govern government governor governorate gown gps gradual gradually graduate graduation
graffiti grain gram grand grandchildren granddaughter grandfather grandma grandmother grandpa grandparents grandson grant grape grapevine graph grass grave
graveyard gravity gray grease great greatly greedy greek green greet grenade grew grey grief grill grilled grocer groceries grocery groom grotto grottoes
ground group grow grown growth guarantee guard guess guest guidance guide guidebook guided guideline guilty guitar gulf gum gun guns guy gym gymnasium gypsy
habit had hadn hadnt haggle hair haircut hairdresser hairdryer halal half halfway hall hallway hammer hand handbag handful handicraft handkerchief handle
handmade handshake handy hang happen happened happily happy harassed harassment harbor harbour hard hardly hardware harm harmony harp harsh harvest has hasn
hasnt hat hate have haven havent hazard hazardous he head headache headquarters headscarf headscarves heal health healthy heap hear heard heart heat heated
heater heatstroke heatwave heaven heavily heavy hedgehog heel height heir held helicopter hellenistic hello helmet help helped hence hepatitis her herb herbal
here hermit hero heroes hers herself hes hesitate hey hi hibiscus hidden hide high highest highland highly highway hijab hijack hike hiker hill hilltop him
himself hire hired his historian historic historical history hit hitchhike hitchhiker hittite hobbies hobby hockey hold holder hole holiday hollow holy home
homeland homemade homesick homestay homosexual honest honey honeymoon honor honour hook hookah hop hope horizon horn horrible horror horse horseback hose
hospital hospitality host hosted hostel hot hotel hour hourly house household how however hows hug huge human humanitarian humble humid humidity humor hundred
hung hunger hungry hunt hunter hurry hurt husband hut hygiene hygienic i ibuprofen ice iceberg icon iconic id idea ideal identify identity if iftar ignore ill
illegal illness illnesses im image imagine immediate immediately immigrant immigration immunization impact impolite import important imported impossible
impressive improve improved in incense inch incident include included inclusive income incorrect increase incredible indeed independence independent index
indian indigestion individual indoor industrial industry inexpensive infant infected infection inflation influence influencer info inform informal information
ingredient inhabitants inhabited inhaler initial inject injection injured injuries injury ink inlaid inland inn inner innocent inns inquire inquiry
inscription insect insecure inside insist inspect inspection inspired instagram instance instant instantly instead institute instruction instructor instrument
insulin insult insurance insured intelligence intend intense intention interest interested interesting interfere interior intermediate internal international
internet interpret interpreter interrogation intersection interview into intolerance intolerant intro introduce introduction invade invaded invasion invent
invest investment investor invisible invitation invite invited invoice involved inward iranian iraqi iris iron irrigation is islamic island isn isnt isolated
israeli issue it italian itch itchy item itineraries itinerary its itself ive ivory jacket jail jam january japanese jar jars jasmine jaw jazz jealous jeans
jeep jellyfish jetlag jewel jeweler jeweller jewellery jewelry jewish jihad job jobs join joint joke jordanian journal journalism journalist journey joy judge
juice july jump june jungle junk just justice karaoke karate kayak keen keep kept kettle key keyboard keychain keys kick kid kidnapped kidney kids kill killed
kilo kilogram kilometer kilometre kind kindergarten kindly king kingdom kiosk kiss kit kitchen kitchenette kite kitten km knee knew knife knit knives knock
knot know knowledge known korean kosher kurdish kuwaiti label labor laboratory labour lace lack lactose ladder ladies lady lagoon laid lake lakeside lamb lamp
land landed landlord landmark landmine landscape landslide lane language lantern laptop large largely largest laser last late lately later latest latte latter
laugh laughter launch laundromat laundry lavender law lawn lawrence laws lawyer lay layer layover lazy lead leader leaf leaflet league leak lean learn learned
learner least leather leave lebanese lecture led ledger left leftover leg legal legend legs lemon lemonade lend length lens lenses lentil leopard lesbian less
lesson let lets letter lettuce levant levantine level lgbt liberation librarian libraries library libyan lice licence license licensed lid lie lied life
lifeguard lifestyle lifetime lift light lighter lighthouse like likely limestone limit limitations limited line linen link linked lion lip lips lipstick
liquid liquor lira list listen listened literature litter little live lively liver livestock lizard load loan lobby local locally location lock locked locker
locksmith lodge log logic logical logistical logistics lone lonely long longer longest look looked loom loose loot looted lord lose loss lost lot lotion lots
lottery loud lounge love lovely lovers low lower loyal luck luckily lucky luggage lump lunch lunches lunchtime lung luxurious luxury lyrics machine machinery
mad madam made magazine magic magnet magnificent mail mailbox main mainland mainly maintain major majority make makeup malaria male mall malnutrition mamluk
mammals man manage manager mandatory mango mangoes manicure mankind manner mansion manual manufacture manufacturer manuscript many map marathon marble march
marijuana marina marine mark market marriage married marry martial martyr marvelous mask mass massacre massage master mat match matcha matched matches
material maternity math mathematics maths matter mattress mature mausoleum maximum may maybe mayor me meadow meal mean meaning meant meanwhile measles measure
meat mechanic medal media medical medication medicinal medicine medieval meditation medium meet melon melt member membership memorial memories memory men mend
mental mention mentioned menu merchandise merchant mercy mere merely merge merry mesopotamia mesopotamian mess message messy met metal meteor meter method
metre microwave middle middleman midwife might migraine migrant migration migratory mild mile military militia milk mill millet minaret mind mine mineral
miniature minibus minibuses minimal minimum minister ministries ministry minor minorities minority mint minus minute miracle mirror miscarriage mislead miss
missile missionary mist mistake mistaken mix mixed mixture mob mobile mobility mode model modem moderate modern modest modesty moisture mold mom moment
monarchy monasteries monastery monastic monday money mongol monk monkey monsoon month monthly monument mood moon moped moral more moreover morning moroccan
mortar mosaic mosque mosquito mosquitoes most mostly motel moth mother motion motorbike motorcycle motorway mountain mountainous mourning mouse moustache
mouth move movement movie much mud muddy muffin mugged mulberry mule multiple multiply mum mummies mummy mural murder murdered muscle museum mushroom music
musical musician muslim must mutton my myself mystery myth mythology nabataean nail naked name named namely nanny nap napkin narrow nation national
nationalities nationality nationwide native natural naturally nature nausea nauseous navigation navy near nearby nearest nearly neat necessary neck necklace
need needed needle negative neglect neglected negotiate negotiation neighbor neighborhood neighborly neighbour neighbourhood neither nerve nervous nest net
nets network neutral never nevertheless new newborn newly newlyweds news newspaper next nice niece night nightclub nightlife nightmare nine nineteen ninety
ninth no noble nobody nod noise noisy nomad nomadic nominated none nonsense nonstop noodle noon nor noria norm normal normally north northeast northeastern
northern northwest northwestern norwegian nose nosebleed not note notebook nothing notice notify novel november now nowadays nowhere nuclear nudity numb
number numerous nun nuns nurse nursery nutrition nuts oak oases oasis oath oats obelisk obey object obligatory oblige observatory observe obsidian obstacle
obtain obvious obviously occasion occasionally occupation occupied occupy occur ocean october octopus odd of off offend offended offense offensive offer
offered office officer official offline offroad often oil oils ointment ok okay old oldest olive omelette on once one onion online only onto onward opal open
opened opera operate operation operator opinion opponent opportunities opportunity opposite opposition optician option optional or oral orange orchard
orchestra orchid order ordinary organ organic organisation organise organization organize organized organizer oriental orientation origin original ornament
orphan orphanage orthodox ostrich other otherwise ottoman ought our ours ourselves out outage outbreak outdoor outer outfit outlet outline outlook outside
outskirts oven over overall overcharge overcharged overcome overcrowded overland overlook overpriced overseas overstay overstayed overview owe owl own owned
owner ownership oxygen oyster pace pack package packed paddle padlock pagan page paid pain painkiller paint painted painter pair pakistani palace pale
palestinian palm palpitations pan pancake panel panic panorama panoramic pants paper papyrus parade parallel parasite parasol parcel pardon parent park parked
parliament parrot parsley part particular particularly parties partly partner partridge party pass passage passed passenger passion passport password past
pasta paste pastries pastry pasture patch path patience patient patriarch patrol pattern pause pavement paw pay payments peace peaceful peach peaches peacock
peak peanut pear pearl peas peculiar pedestrian peel pen penalties penalty pencil penicillin peninsula pension people pepper per percent perfect perform
performance performers perfume perhaps period permanent permission permit permitted persecuted persecution persian person personal personality persuade pest
pesticide pet petition petrol petroleum pets pharmacies pharmacist pharmacy phase phenomenon phoenician phone phonetic photo photocopy photograph photographed
photographer photographing photography photojournalist phrase physical physician physiotherapy pianist piano pick picked pickle pickled pickpocket pickup picnic picture pie
piece pig pigeon pigs pile pilgrim pilgrimage pill pillar pillow pilot pin pinch pine pineapple pink pint pipe pirate pistachio pistol pit pitch pity pizza
pizzeria placard place plague plain plan plane planet planetarium planned plant plaster plastic plate plateau platform platter play player playground pleasant
please pleasure plenty plow plug plum plumber plural pneumonia pocket podcast poem poet poetry point pointed poison poisoned poisonous pole police policeman
policemen policies policy polio polish polite politely political politician politics pollen polluted pollution pomegranate pond pony pool poor poorly pop
popcorn poppy popular populated population porcelain porch pork port portable porter portion portrait position positive possess possession possibilities
possibility possible possibly post postage postal postcard poster postpone postponed pot potable potato potatoes potter pottery poultry pound pour poverty
powder power powered practical practice praise pram prawn pray prayed prayer preach precautions precious precipitation precise predict prefer preferable
preferably preference preferred pregnancy pregnant prehistoric prejudice prepaid preparation prepare prepared prescription presence present presentation
preservation preserve preserved president press pressure prestigious pretend prettiest pretty prevent prevention previous price priced pricey pride priest
primary prince princess principal print printed printer prior priorities priority prison prisoner privacy private privately prize probable probably problem
procedure proceed process procession produce produced producer product production profession professional professor profile profit program programme progress
prohibited project promenade promise promised promote promotion prompt pronounce pronounced pronunciation proof propaganda proper properly properties property
prophet proposal propose prostitute prostitution protect protected protection protector protein protest protestant protester proud prove provide provided
provider province provisions pub public publication publicly publish published pubs pull pulse pump pumpkin punctual puncture punctured punish punished
punishment pupil puppet puppies puppy purchase purchased pure purification purifier purple purpose purse push pushchair put puzzle pyramid quail quake
qualified qualify quality quantity quarantine quarrel quarries quarry quart quarter quay queen query question queue quick quicker quickest quickly quiet
quietly quilt quit quite quiz quota quote rabbi rabbit rabies race racism racist rack radiation radio raft raid rail railroad railway rain rainbow raincoat
rainfall rainy raise raisins ramadan ramp ran ranch random range rank rape raped rapid rapidly rare rarely rash rate rather ration rats raw ray razor reach
reached react reaction read reader ready real realise realistic reality realize really rear reason reasonable reasonably rebuild rebuilt receipt receive
received recent recently reception recharge recipe recite recognize recognized recommend recommendation recommended reconstruct reconstructed reconstruction
record recorded recover recovered recovery recreation recycle recycled red reduce reduction reef refer reference reflect reflection refrigerator refuge
refugee refund refundable refunded refusal refuse refused regard regime region regional register registered registration registry regret regular regularly
regulation reign reject rejected relate related relation relationship relative relatively relax relaxed release released relevant reliable relic relief
relieve religion religious rely remain remained remark remarkable remedies remedy remember remind reminder remote remove removed renaissance rename renew
renewal renewed renovate renovated renovation rent rental reopen reopened repair repaired repatriation repeat repeated repeatedly repellent replace replaced
replacement replica reply report reported reporter represent representative reptile republic reputable reputation request requested require required
requirement rescue rescued research researcher reservation reserve reserved reservoir residence residency resident residential resist resistance resolution
resort resource respect respected respectfully response responsibilities responsibility responsible rest rested restoration restore restored restrict
restricted restriction restroom result resume resumed retail retire retired retirement retreat return returned reunion reunite reveal revenge review revise
revolution revolutionary reward rhythm rib ribs rice rich rickshaw rid ridden ride rider ridge ridiculous rifle right ring riot ripe rise risen risk risky
ritual rival river riverbank riverside road roar roast roasted rob robbed robber robberies robbery robe robot rock rocket rocky rod rode role roll roman
romance romantic roof rooftop room root rope rose rotten rough roughly round roundabout route router routine row royal royalty rub rubber rubbish rucksack
rude rug rugs ruin ruined rule ruler rumor rumour run rural rush russian rust rusty sabotage sack sacred sacrifice sad saddle sadly safari safe safeguard
safely safer safest safety saffron sage said sail sailor saint salad salaries salary sale salon salt salted salty salvation same sample sanctions sanctuary
sand sandal sandstone sandstorm sandwich sandwiches sandy sang sanitary sanitizer sank sarcophagus sat satellite satisfied satisfy saturday sauce saudi sauna
sausage save saved savory saw say says scale scallop scam scammed scammer scan scanner scar scarce scarcely scared scarf scarves scary scatter scattered scene
scenery scenic scent schedule scheduled scholar scholarship school science scientific scientist scissors scold scooter score scorn scorpion scrape scratch
screen screw screwdriver script scripture scroll sculptor sculpture sea seafood seafront seal sealed seaport search searched seaside season seasonal seat
seatbelt seated secluded second secondhand secret secretary sect section secular secure secured securely security sediment see seed seek seem seen sees
segregated segregation seize seizure seldom select selected selection seleucid self selfie sell seller semester seminar send senior sense sensitive
sensitivity sent sentence separate separated separately separation september sequel series serious sermon servant serve served server service sesame session
set settle settled settlement settlers seven seventeen seventeenth seventh seventy several severe severely sew sewage sewing sex sexual shade shaded shadow
shake shall shallow shame shampoo shape shaped share shared shark sharp shattered shave shaved shaver shawl she shed sheep sheepskin sheet shelf shell shelter
shelves shepherd shes shield shift shine shiny ship shipment shipped shipwreck shirt shisha shock shoe shoelaces shoemaker shook shoot shop shopkeeper shore
shoreline short shortage shortcut shorten shorter shortest shot should shoulder shouldnt shout shovel show showed shower shown shrimp shrine shrink shut
shutter shuttle shy sick side sidewalk siege sight sign signal signature signed significance significant silence silent silk silly silver silversmith sim
similar simple simply since sincere sing singer single sink sir siren sister sit site situated situation six sixteen sixth sixty size skate skateboard
skeleton sketch ski skies skill skilled skin skip skipped skirt skull sky skyline slang slaughter slaughtered slave slavery sleep sleeper sleeve slept slice
slide slight slightly slim slip slipped slippers slippery slope slot slow slowly small smallest smart smartphone smell smile smoke smoked smoker smooth
smoothie smuggle smuggled smugglers snack snail snake snakebite sneakers sneeze sniper snore snorkel snow snowboard snowfall snowstorm snowy so soaked soap
soccer social societies society sock socket sodden sofa soft soften softly software soil solar sold soldier sole solemn solid solo solution solve some
somebody someday somehow someone something sometime somewhat somewhere son song soon sore sorrow sorry sort soul sound soup sour source south southeast
southeastern southern southernmost southwest southwestern souvenir sovereign sow soy spa space spacious spade span spanish spare sparkling spas speak speaker
special specialist speciality specially specialties specialty species specific spectacular speech speed spell spelled spend spent spice spiced spicy spider
spill spilled spin spinach spine spiral spirit spiritual spit spite splendid split spoil spoiled spoke spoken sponge sponsor sponsored sponsorship spoon sport
spot spotted spouse sprained spray spread spring spy squad square squat squid stabbed stability stable stadium staff stage stain stained stair stairway stall
stamp stamped stand standard star stare start started startup state statement station stationery statistics statue status stay stayed steady steak steal steam
steel steep steeper steer stem step stepfather stepmother sterile stew stewed stick sticker sticky stiff still sting stir stitch stitches stock stole stolen
stomach stomachache stone stonework stony stood stool stop stopover stopped storage store stored stories storm stormy story storyteller stove straight strange
stranger strap strategic strategy straw strawberries strawberry stray stream street strength strengthen stress stressed stretch stretcher strict stricter
strictly strike string strip stripe stroke stroll stroller strong strongest strongly structural structure struggle stubborn stuck student studied studies
studio study stuff stuffed stuffy stung stupid style subject submarine submit subscribe subscription substance subtitle suburb subway succeed success
successfully such suck sudanese sudden suddenly suffer suffered sufficient sugar sugary suggest suggested suggestion suhoor suicide suit suitable suitcase suite
sultan sum summary summer summit sun sunbathe sunblock sunburn sunburned sunburnt sunday sunflower sunglasses sunk sunny sunrise sunscreen sunset sunshine
sunstroke super superb superior supermarket superstition supper supplies supply support supported supporter suppose supposed surcharge sure surely surf
surface surgeon surgeries surgery surname surprise surprised surprisingly surrender surround surrounded surveillance survey survival survive survived survivor
suspect suspected suspended suspicion suspicious sustainable swallow swallowed swam swamp swap swear sweat sweater swedish sweep sweeper sweet sweetened
sweeter swell swept swift swim swimmer swimsuit swimwear swing swiss switch switched swollen sword swum symbol symbolic sympathy symptom synagogue syndicate synthetic
syriac syrian syringe syrup system table tablecloth tablet taboo tag tail tailor take takeaway taken takeoff takeover tale talent talk talked tall tallest
tame tan tank tap tape taps target targeted tariff task taste tasted tasty tattoo taught tax taxes taxi tea teach teacher team teapot tear technical
technician technique technology teenage teenager teeth telecom telegram telephone telescope television tell temper temperature temple temporarily temporary
tempt tempted ten tenant tend tender tennis tense tension tent term terminal terrace terraced terrain terrible terribly terrific terrified territories
territory terror terrorism terrorist test tested tetanus text textbook textile texture than thank that the theater theatre theft their them theme themselves
then theory therapist therapy there therefore thermal thermometer these they theyll theyre theyve thick thicker thief thieves thigh thin thing think thinner
third thirsty thirteen thirty this thorn thorough those though thought thousand thread threat threaten threatened three threw thrill thriller throat throne
through throughout throw thrown thumb thunder thunderstorm thursday thus thyme tick ticket tide tidy tie tied ties tiger tight tile tiled till timber time
timeline timetable tin tiny tip tips tire tired tissue title to toast tobacco today toddler toe toes together toilet toiletries told tolerance tolerant
tolerate toll tomato tomatoes tomb tombstone tomorrow ton tone tongue tonic tonight tonsillitis too took tool tooth toothache toothbrush toothbrushes
toothpaste top topic topless torch torches torn tornado tortoise torture tortured total touch touched tough tour tourism tourist touristic touristy tow toward towed
towel tower town townhouse toxic toy toys trace track trade traded trader tradition traditional traffic tragedy tragic trail train trained trainee trainer
transaction transfer transferred transgender transit transition translate translated translation translator transport transportation transported trap trapped
trash trauma traumatic travel traveled traveler travelled traveller traverse tray treasure treasury treat treated treatment treaty tree trek trekked trekker
tremble tremor trench trend trendy trial triangle tribal tribe tribute trick tricked tricky tried tries trim trip triumph triumphal trolley troops tropical
trouble troubled trousers trout truce truck true truffle truly trumpet trunk trust trusted trustworthy truth try tube tuesday tuition tulip tummy tuna tune
tunisian tunnel turban turkish turmeric turn turnip turquoise turtle tutor tweezers twelfth twelve twentieth twenty twice twin twist twisted two tying type
typed typhoid typical tyre ugly ulcer ultimate umayyad umbrella unable unacceptable unaccompanied unattended unavailable unbelievable uncle uncomfortable
uncommon unconscious uncovered undamaged under undercooked underground underneath understand understood undertake underwater underwear undiscovered unemployed
unemployment unesco unexpected unexploded unexplored unfair unfinished unforgettable unfortunately unfriendly unhappy unhealthy uniform uninhabited union
unique unit unite united unity universal universe universities university unknown unless unlicensed unlike unlikely unlimited unlock unlocked unmarked
unmarried unnecessary unofficial unpack unpaid unpaved unpleasant unreliable unrest unsafe unsanitary unstable unsuitable until untouched unusual unwell up
update updated upgrade upgraded upload upon upper upright upset upside upstairs uptown upward urban urge urgent urgently urinal urinate urine us usable usage
use used useful useless user using usual usually utensils utilities utility vacancies vacancy vacant vacation vaccinate vaccinated vaccination vaccine vague
vain valet valid validity valley valuable value van vanilla vape varieties variety various vary vase vast vat vault vaulted vegan vegetable vegetarian
vegetation vehicle veil veiled velvet vendor venom venomous ventilation venue verandah verb verbal verdict verification verified verify verse version vertical
very vessel vest veteran veterinarian veterinary via vibrant victim victory videos view viewed viewpoint villa village villager vine vinegar vineyard vintage
violate violation violence violent violin viral virgin virtual virtue virus viruses visa visibility visible vision visit visited visitor visual vital vitamin
vlog vlogger vocabulary voice void volcanic volcano volcanoes volleyball volt voltage volume volunteer vomit vomited vote voted voter voucher vowel voyage
vulnerable vulture wade wage wagon waist wait waited waiter waitress wake walk walked walker wall walled wallet walnut wander want wanted war warehouse
warfare warm warmer warmest warmth warn warned warning warrior warship was wash washed washroom wasn wasnt wasp waste wasted watch watched watches watchtower
water waterfall waterfront watermelon waterproof waterwheel wave wax way ways we weak weaken wealth wealthy weapon wear weather weave weaver web website
wednesday weed week weekday weekend weekly weigh weighed weight weird welcome welcomed welfare well went were werent west western westerner westernmost wet
wetland weve whale what whatever wheat wheel wheelchair when whenever where whereabouts wherever whether which whichever while whilst whip whiskey whisky
whisper whistle white who whoever whole wholesale wholesaler whom whose why wi wicked wide widely wider widow width wife wifi wig wild wildcat wildflower
wildlife will win wind windmill window windscreen windshield windy wine winemaker wineries winery wing winner winter wipe wire wisdom wise wish wished wishes
witch with withdraw withdrawal withdrawn within without witness witnesses wives woke woken wolf wolves woman women won wonder wondered wont wood wooden
woodwork woodworker wool woolen word wore work worked worker workshop world worldwide worm worn worried worries worry worse worship worshipped worst worth
worthwhile worthy would wouldnt wound wounded wrap wrapped wreath wreck wrist wristband write writer written wrong wrote yacht yard yarn yazidi year yearly
yeast yelled yellow yemeni yes yesterday yet yezidi yield yoga yoghurt yogurt you youd youll young younger youngest your youre yourself yourselves youth youve
zebra zero zinc zipper zodiac zone zoo zoom zoos zucchini
""".split())
# Endings of English words that are not in the list: "sightseeing", "brightness"
_ENGLISH_ENDING_RE = re.compile(r"\w{3,}(?:ings?|ness|ful|less|ght|ghts|ously|ally)$")


def is_listed(word: str) -> bool:
    """Whether the list has a word in small letters, or its singular: "lions", "beaches", "bodies"."""
    if word in ENGLISH_WORDS or len(word) < 5 or not word.endswith("s") or word.endswith("ss"):
        return word in ENGLISH_WORDS
    is_es = word.endswith(("ches", "shes", "sses", "xes", "zes")) and word[:-2] in ENGLISH_WORDS
    return word[:-1] in ENGLISH_WORDS or is_es or word.endswith("ies") and word[:-3] + "y" in ENGLISH_WORDS


def is_english_word(word: str) -> bool:
    """Whether a word in small letters is English, or ends like one: "sightseeing"."""
    return is_listed(word) or _ENGLISH_ENDING_RE.fullmatch(word) is not None
