"""6,300 more English words that are no typing mistakes: "attached" is not "attacked", "ambiance" is not "ambulance", "denial" is not "dental".

They are the words of the smallest levels (10 and 20) of SCOWL 2020.12.07, http://wordlist.aspell.net, that `english_words` lacks, and those of
level 35 that would turn into an emergency or a medical word. Left out are the ones that travellers type for such a word: "robed" for
"robbed", "hart" for "heart", "breadth" for "breath".

SCOWL is Copyright 2000-2011 by Kevin Atkinson. Permission to use, copy, modify, distribute and sell these word lists, the associated scripts,
the output created from the scripts, and its documentation for any purpose is hereby granted without fee, provided that the above copyright
notice appears in all copies and that both that copyright notice and this permission notice appear in supporting documentation. Kevin Atkinson
makes no representations about the suitability of this array for any purpose. It is provided "as is" without express or implied warranty.
"""

from core.ingress.english_words import is_english_word

COMMON_WORDS = frozenset("""
aardvark abandon abandoning abandons abbreviate abbreviated abbreviates abbreviating abbreviation abbreviations abide abilities ability abnormal
abnormally abolish abolished abolishes abolishing abolition abort aborted aborting abortion aborts absence absent absolute absorb absorbed absorbing
absorbs abstract abstraction absurd abuse abused abuses abusing abusive abysmal academic academics accelerate acceptable acceptance accepted accepting
access accessed accesses accessing accidental accidentally accommodation accompanied accompanies accompany accompanying accomplish accomplished
accomplishes accomplishing accord accordance accorded accordingly accords accountant accountants accounted accounting accumulate accumulated
accumulates accumulating accuracy accurately accusation accusations accuse accused accuses accusing accustom accustomed accustoming accustoms achieve
achieved achievement achievements achieves achieving acid acing acknowledge acknowledged acknowledges acknowledging acorn acoustic acquaintance
acquire acquired acquires acquiring acquisition acronym acronyms acted acting activate activated activates activating actively actor actors acts
actually acute adapt adaptation adapted adapting adaptor adapts added addict addicted addicting addictive addicts adding addition additional
additionally additions addressed addressing adds adequate adequately adhere adhered adheres adhering adjacent adjective adjust adjusted adjusting
adjustment adjustments adjusts administer administered administering administers administration administrative admirable admiration admire admit
admits admitted admittedly admitting adopt adopted adopting adoption adopts advanced advancing advantageous advent adverse adversely advert advertise
advertised advertisement advertisements advertises advertising advertize advertized advertizement advertizements advertizes advertizing adverts
advisable advised adviser advisers advising advisor advisors advisory advocate advocated advocates advocating aesthetic aesthetically affair affairs
affect affected affecting affection affects aforementioned afterward aged ageing agency agenda agent agents ages aging agony agreed agreeing aided
aiding aimed aiming aims aircraft airy akin alarmed alarming alas albeit alert algebra algebraic algorithm algorithms alias aliases alien aliens align
aligned aligning alignment aligns aline alined alinement alines alining allegation allegations allege alleged allegedly alleges alleging alleviate
alliance allies allocate allocated allocates allocating allocation allocations allowable allowing ally alongside aloud alpha alphabetic alphabetical
alter alteration alterations altered altering alternate alternatively alters altho amateur amaze amazed amazes amazing amazingly ambassador ambiance
ambient ambiguities ambiguity ambiguous ambitious amend amended amending amendment amends ample amplifier amused amusement amusing anagram analog
analogous analogue analogy analyse analysed analyses analysing analysis analyst analyze analyzed analyzes analyzing anarchy anatomy ancestor anecdota
anecdote anecdotes angel angels anger anguish announced announcement announcements announcing annoyance annoyed annually anomalies anomaly anorak
anoraks answered answering anthology anticipate anticipated anticipates anticipating anticipation antidote antisocial anyplace apathetic apathy
apologise apologised apologises apologising apologized apologizing apostrophe appal appall appalled appalling appallingly appalls appals apparatus
apparatuses apparently appeal appealed appealing appeals appearance appearances appeared appearing append appended appending appendix appends applause
applicable applicant applicants applied applying appoint appointed appointing appoints appraisal appreciated appreciating appreciation approached
approaching appropriately approval approve approved approves approving approximate approximately approximation arbitrarily arbitrary arcade arcane
archaic archived archiving arena arguable arguably argued arguing arisen arising arithmetic arming arose arranged arranging array arrays arresting
arriving arrogance arrogant arrow arrows arse article articles artificial artificially artistic arts ascend ascended ascending ascends ashcan ashes
ashing asking asks aspect aspects assault assemble assembled assembler assembles assembling assembly assert asserted asserting assertion asserts
assess assessed assesses assessing assessment asset assets assign assigned assigning assignment assignments assigns assist assisted assisting assists
associate associated associates associating association associations assort assorted assorting assorts assumed assuming assumption assumptions assure
assured assures assuring asterisk asterisks astronomer astronomers asynchronous atheism atheist atheists atlas atmospheric atom atomic atoms
atrocities atrocity attached attaching attachment attacking attain attempted attempting attendance attendant attended attending attorney attorneys
attract attracted attracting attractive attracts attribute attributed attributes attributing audible authorisation authorise authorised authorises
authorising authorization authorize authorized authorizes authorizing autobiography automate automated automates automatically automating automobile
automobiles availability avoided avoiding await awaited awaiting awaits awarded awarding awareness awfully axes axiom axioms axis backbone backed
backing backlog backspace bacteria bacterias bacterium bade baffle baffled baffles baffling bailing bait baking balanced balancing ballot banal banana
bandwagon bandwidth bang bankrupt banning bans bark barked barking barks barn barns baroque barred barring barrister barristers based bash bashed
bashes bashing basically basing bask bass basses bastard bastards batch batters baud bauds beam bean bearded bearding bearing beating beautiful beauty
becoming beet beforehand beginning begs behalf behaved behaving believable believed believer believers believing belonged belonging beloved bending
beneficial berth beta bets betted betting beware bias biased biases biasing biassed biassing biblical bickie bidding bids bigger bigot bigoted bigotry
bikkie billfold billion billions binary bind binding binds biochemistry biological biologist biologists biology biting bitmap bits bitterly bizarre
blackboard blackmail blade blades blamed blaming blasted blasting blatant blatantly bleached blessed blessing blest blindly blink bliss blob blocking
bloody blowing blue blues blurb boating bobs bode bogged bogging boggle boggles bogs bogus boiling bolt bombing bond boney bonus bony booking booklet
bookshop bookshops boom boost boot boots borderline boredom boring borne borrowed borrowing bothered bothering bounce boundaries boundary bout bracket
bracketed bracketing brackets brake brakes branded branding breach breaches breaking breathed breathing bred breed breeding breeds brethren briefly
brigade brighter brightest brightly brightness brilliant brilliantly bringing broaches broadcasted broadcasting broadly broker brotherly browse
browsed browses browsing brunt brutal bubble buck bucks buffer buffered buffering buffers bugger buggers building buildings bulk bull bulletin bully
bundle buoy burden burdened buried burner burning burped burred bursted bursting burying business businesses bust buttery buttes buyer buyers buying
buys bypass byte bytes cabbage cabinet cabled cabling caffeine calculate calculated calculates calculating calculation calculations calculator
calculus caller calling cameo campaigned campaigning canceling cancelling candidate candidates cannon canonical cans capabilities capability
capitalism capitalist caps captured capturing cardboard cared carefully caring carried carrying cartoon cartoons cartridge cartridges cased cashed
casing cassette cassettes cast casting casts catalog catalogs catalogue catalogues catastrophic catching categorically categories category cater
catered catering caters cats caught causal causality caused causing caveat ceased ceasing ceiling celebrated celebrating cellular censor censored
censoring censors censorship censused cent centered centering centrally centred centring certainty chairman challenged challenging champion chancellor
changeover changing chaotic chap chaps chapter chapters char characteristic characteristics charged charging charitable charmed charming chars chart
charts chased chasing chatted chatting cheaper cheaply cheating checked checker checking cheerful chemistry cheque chequed chequer cheques chequing
chestnut chew chewed chewing chews childish chip chips choosing chop chopped chopping chops choral chord chorus chuck chucked chucking chucks chunk
chunks cider cigaret cigarette circa circuit circuitry circuits circular circulate circulated circulates circulating circulation circumstance
circumstances cite cited cites citing civilisation civilise civilised civilises civilising civilize civilized civilizes civilizing claimed claiming
clarification clarified clarifies clarify clarifying clarity clashed classed classification classified classifies classify classifying classing
cleaned cleanest cleaning cleanlier cleanly cleanser clearance cleared clearer clearest clearing cleverer cleverest click climate climbed climbing
clinical clip clipped clipping clips clipt clique clog clone clones closer closet closing clothe clothed clothing clumsy cluster clusters coarse coded
coding coherent coincide coincidence coined coining coke collaboration collapsing collar collate collated collates collating colleague colleagues
collected collecting collective colon colored coloring coloured colouring coma combination combinations combined combining comfortably coming comma
commandment commandments commas commence comment commentary commentator commentators commented commenting comments commercially commissioned
commissioning commit commits committed committee committees committing commodity commonly communal communicate communicated communicates communicating
communication communications communism communist communists compact comparable comparative comparatively compared comparing comparison comparisons
compassion compatibility compatible compel compelled compelling compels compensate compete competed competence competent competes competing
competitive competitor competitors compilation compile compiled compiler compilers compiles compiling complacent complained complaining complement
complementary completed completeness completing completion complexity complicate complicates complicating complication complications compliment comply
component components compose composed composer composers composes composing composite composition compound comprehend comprehensible comprehension
comprehensive compress compressed compresses compressing compression comprise comprised comprises comprising compromise compulsion computation
computational compute computed computerise computerised computerises computerising computerize computerized computerizes computerizing computes
computing concatenate concatenated concatenates concatenating conceal concealed concealing conceals concede conceivable conceivably conceive conceived
conceives conceiving concentrate concentrated concentrates concentrating concentration concept conception concepts conceptual concerning concerto
concise concluded concluding concrete concur concurrently condemn condemnation condemned condemning condemns condense condensed condenses condensing
conditional conditioned conditioning condom condone conduct conducted conducting conductor conducts confess confessed confided confident confidential
confidentiality configuration configurations configure configured configures configuring confine confined confines confining confirmed confirming
conflicted conflicting conform confront confronted confronting confronts confuse confuses confusing confusion congest congested congesting congestion
congests congratulate congratulations conjecture conjunction connecter connecting connector connexion connexions connotation connotations conscience
consciously consciousness consecutive consensus consent consented consenting consents consequence consequences consequent consequently considerable
considerably considerate consideration considerations considered considering consisted consistency consistent consistently consisting consolation
console conspicuous conspiracy constantly constituency constituent constituents constitute constitutes constitution constitutional constrain
constrained constraining constrains constraint constraints construct constructed constructing constructive constructs consult consultancy consultant
consultants consultation consulted consulting consults consume consumed consumer consumes consuming consumption contacted contacting contained
container containing contemplate contemplated contemplates contemplating contemporary contempt contend contention contentious context contexts
continent continental continual continually continuation continuations continued continuing continuity continuous continuously continuum contour
contraception contracted contracting contradict contradicted contradicting contradiction contradictory contradicts contrary contrast contravention
contribute contributed contributes contributing contribution contributions contributor contributors contrive contrived contrives contriving controlled
controller controllers controlling controversial controversy convenience conveniently convention conventional conventions converse conversely
converted converter converting convertor convey convict convicted convicting conviction convictions convicts convince convinced convinces convincing
convincingly cookie cooking cooky cooled cooling cooperate cooperation coordinate coordinates coordination cope coped copes copied coping copying
copyright cord cords corporate corporation corrected correcting correction corrections correctly correlate correlation correspond corresponded
correspondence corresponding corresponds corrupted corrupting cosmic cosmology costed costing costly cosy counsel counseled counseling counselled
counselling counsels counted counterexample counterpart counterparts counting countless county coupled coupling covered covering cozy cracked cracking
cramp cramped cramping crap crashing crass crawled crawling crazed creased created creating creation creator credibility credible creed creep cried
crisp crisps criteria criterion criterions critic critical criticise criticised criticises criticising criticism criticisms criticize criticized
criticizes criticizing critics crossroad crossword crowding crucial crude cruelty cruised cruising crunch crunched crunches crunching crush crushes
crushing crying cryptic crystal crystals cube cubic cuckoo cuddly cull culprit cumbersome cumming cums cumulative cunning cupboard cups curd curds
cured curing curiosity curiously curly currently curriculum curse cursor custard customary cute cuts cutting cycled cycling cylinder cynic cynical
daft damaging damn damnation damned damning damns danced dancing dangerously danker dared daring darkness darling dash dashed dashes dashing database
databases dating datum daylight daytime deadly dealing dealt debatable debate debated debates debating debug debugged debugger debugging debugs decay
decided deciding decimal declared declaring declined declining decode decoded decodes decoding decreased decreasing dedicate dedicated dedicates
dedicating deduce deduced deduces deducing deduction deductions deed deeds deem deemed deeming deems deeper deepest deeply default defaults defeated
defeating defect defective defects defended defending defensive deficiencies deficiency define defined defines defining definite definitely definition
definitions definitive defy degenerate degradation degrade degraded degrades degrading deity delaying delete deleted deletes deleting deletion
deliberate deliberately delicate delicious delight delighted delightful delighting delights delimiters delivering delta delusion demanded demanding
demented demise democracy democratic democratically demolish demolishes demolishing demonstrate demonstrated demonstrates demonstrating denial denied
denies denominator denote denotes dense density dent deny denying departmental dependance dependant depended dependence depending depress depresses
depressing depression deprive deprived deprives depriving deputy derange deranged deranges deranging derivative derive derived derives deriving
derogatory descend descended descending descends described describing description descriptions descriptive deserted deserter deserting deserved
deserving designate designated designates designating designed designing desirable desired desiring desktop despair desperate desperately despise
despite destination destine destined destines destining destroy destroying destroys destructive detach detached detaches detaching detailing detect
detectable detected detecting detection detective detects deter determination determined determining deterrent detract devastate devastated devastates
devastating developed developer developers developing deviation devious devise devised devises devising devoid devote devoted devotes devoting
diagnosis diagnostic diagnostics diagram diagrams dial dialed dialing dialings dialled dialling diallings dialog dialogue dials dictate dictator
dictatorship dictionaries dictionary dies differed differential differentiate differently differing digest digging digit digits digs dilemma
dimensional dined diner dining dire directed directing directive directives directories directory disable disables disabling disadvantage
disadvantages disagreed disagreeing disagreement disappeared disappearing disappoint disappointing disappointment disappoints disastrous disc discard
discarded discarding discards discharge disciplinary discipline disclaimer disco disconnect disconnected disconnecting disconnects discontinue
discontinued discontinues discontinuing discourage discouraged discourages discouraging discoveries discovering discovery discrepancy discrete
discretion discriminate discriminated discriminates discriminating discs discussed discussing disguise disguised disguises disguising disgust
disgusted disgusting disgusts dishonest disk dislike disliked dislikes disliking dismal dismiss dismissed dismisses dismissing disorder disowned
displayed displaying disposable disposal dispose disposed disposes disposing disposition disregard disrupt disruption dissertation dissimilar
dissociated distasteful distinction distinctions distinctive distinctly distinguish distinguished distinguishes distinguishing distort distorted
distorting distortion distorts distract distracted distracting distracts distress distressed distresses distressing distribute distributed distributes
distributing distribution disturbance disturbed disturbing ditch ditto dived divergent diversity divert diverted diverting diverts divided dividing
divine diving division divisions doctored doctrine documentation documented documenting dodge doer dogma dogs dole domain dominant dominate dominated
dominates dominating donated donating dons donut doom doomed dooming dooms dose doses dots dotted dotting doubled doubling doubtful doubtless dour
downright downstairs downwards downy draft drafted drafting drafts dragged dragging dragon drain drained draining drains dramatic dramatically drastic
drastically draught draughted draughtier draughting draughts drawback drawbacks drawing drawings dread dreaded dreadful dreading dreads dreamed
dreaming dreamt dreary dressing dried drift drinking drip dripped dripping drips drivel driving droned dropped dropping drowning drowsed drunken
drying dual dubious duff duly dummy dump dumped dumping dumps dumpster duplicate duplicated duplicates duplicating duplication duration dustbin
dynamic dynamically dynamics eagerly earliest earned earning ears easier easiest eater eating eats eccentric echo echoed echoes echoing echos
ecological ecology economical economically edit edited editing editorial edits educate educated educates educating educational effectively
effectiveness efficiency efficiently egos elaborate elected electing electoral electorate electrify electron electronically elementary elevates
eligible eliminate eliminated eliminates eliminating elite elitist embarrass embarrasses embarrassing embarrassment embed embedded embedding embeds
emerge emerged emerges emerging eminent eminently emit emotion emotional emotionally emotions emphasis emphasise emphasised emphasises emphasising
emphasize emphasized emphasizes emphasizing empirical employe employed employes employing emptied emptying emulate emulation emulator emulators enable
enabled enables enabling enclose enclosed encloses enclosing encode encoded encodes encoding encounter encountered encountering encounters encouraged
encouragement encouraging endeavor endeavour ended ending endings endless endlessly enforce enforced enforces enforcing engage engaged engages
engaging engineered engineering enhance enhanced enhancement enhances enhancing enjoyed enjoying enjoyment enlarge enlarged enlarges enlarging
enlighten enlightened enlightening enlightenment enlightens enormously enquire enquired enquires enquiries enquiring enquiry ensured ensuring entail
entails entered entering enterprise entertain entertained entertaining entertains enthusiasm enthusiastic entirely entirety entities entitle entitled
entitles entitling entity environmental envisage envisaged envisages envisaging envy epic episode episodes equate equation equations equilibrium equip
equipped equipping equips equivalent equivalents erase erased eraser erases erasing ergo erroneous escaped escaping esoteric essay essays essence
essentially establish established establishes establishing establishment establishments esthetic esthetically estimated estimating estimation eternal
eternity ethic ethics etymology evaluate evaluated evaluates evaluating evaluation evened evening evenings evenly eventual evident evidently evolution
evolutionary evolve evolved evolves evolving exaggerate exaggerated exaggerates exaggerating examination examined examiner examining exceed exceeded
exceeding exceedingly exceeds excepted excepting exceptional exceptionally excess excessively exchanged exchanging excitement exciting exclamation
exclude excludes excluding exclusion exclusive exclusively executable execute executes executing execution executive exempt exercised exercising
exhaust exhausting exhaustive exhausts existed existence existing exited exiting expanded expanding expansion expectation expectations expected
expecting expenditure experiencing experiment experimental experimentally experimentation experimented experimenting experiments expertise expire
expires expiring explaining explanation explanations explanatory expletive explicit explicitly exploding exploit exploitation exploited exploiting
exploits exploration explored exploring exponential expose exposed exposes exposing exposure expressed expressing expressway expressways expulsion
extant extended extending extensive extensively extent extents external externally extinction extract extracted extracting extraction extracts
extraneous extraordinarily extraordinary extremer extremist eyesight faced facilitate facing factor factors factual factually faculties faculty
failing fainter faintest fairer fairest fairly fairness fairy faithful fallacious fallacy falling familiarity famine fancy fantasies fantastic fantasy
farce fared farewell farthest fascinate fascinated fascinates fascinating fascist fashionable fashioned fashioning faster fastest fathered fatherly
fatter fatuous faucet favorable favored favoring favour favourable favoured favouring favours feared fearing feasibility feasible feat feather
feathers feathery featured featuring federal feeble feeding feeling feelings feinted feinting feints fellow fellows feminist feminists fend fender
fenders fewest fibre fibres fiction fictional fiddled fiddling fighting figured figuring filed filing filled filling filmed filming filtering filthy
finalise finalised finalises finalising finalize finalized finalizes finalizing financially finding findings fined finer fingered fining finishing
finite firing firmed firmly firstly fiscal fished fishing fits fitted fitting fiver fixing fizzy flagged flagging flamed flares flashed flashing
flaunted flaw flawed flawing flaws fleet flesh flexibility flied flints flip flipped flipping flips floated floating flooding floppy flowed flowing
fluctuation fluctuations fluffy fluid flush flushed flushes flushing flying folded folder folders folding follower followers following fond font fonts
fooled fooling foolish footnote footnotes fora forbad forbade forbidding forced forcibly forcing fore forecasted forecasting foreseeable forestry
forgave forgetting forgiven forgiving formally format formation formats formatted formatting formed formerly forming formula formulae formulation
forthcoming fortnight fortunate fortunately forwarded forwarding foul founding fraction fractions fragment fragments framework frank frankly frantic
freak freaks freed freeing freely freest freeway freeways freezing frequencies frequency friction friended fries frightened frightening fringe
frivolous frown frowned frowning frowns frustrate frustrates frustrating frustration frying fudge fueling fulfil fulfill fulfilled fulfilling fulfills
fulfils fuller fullest fume fumes function functionality functioned functioning functions fund fundamental fundamentalist fundamentally funded funding
funds funnier funniest furred furriest furry furthermore furthest fusion fuss fussy futile fuze fuzzy gained gaining galactic galaxy gang gaol gaps
garble garbled garbles garbling gasolene gasp gateway gathered gathering gays geared gearing gene generalisation generalisations generalise
generalised generalises generalising generalization generalizations generalize generalized generalizes generalizing generate generated generates
generating generic genes genetic genetically genetics genius gentleman gentlemen genuinely geographical geometry getting ghastly gibberish gins giving
gladly glean gleaned gleaning gleans globally glorious glory glossy glow glowed glowing glows gnome gnus gods goldfish goldfishes goodby goodie
goodies goodness goody gore gorged gout governed governing grab grabbed grabbing grabs grace grade grades graduated graduating graffito grammar
grammatical granted granting graphic graphical graphics grasp grateful gratefully gratuitous gratuitously gravitational greasy greater greatest greed
grid grim grind grinding grinds grip griping grips groan gross grosses grossly grounded grouped grouping growing guaranteed guaranteeing guarded
guarding guessed guessing guiding guilt guinea gullible guts gutter guys hack hacked hacker hackers hacking hacks hail hairy halt halted halting halts
halve halves handbook handed handicap handing handled handler handling hanged hanging hangover happening happier happiest happiness hardback harden
hardened hardening hardens harder hardest hardship hardy hare harmful harmless hash hassle hasten hasty hated hating hatred hats having havoc hays
hazy headed header headers heading headline headlines heady healer hearing hearth heartier heartily heating heave heavier heaviest heaving heed hell
helpful helping helpless henceforth herd hereby heresy heritage heroic heroin herring herrings heterosexual hexadecimal hided hideous hideously hiding
hierarchical hierarchy higher highlight highlighted highlighting highlights hilarious hind hinds hindsight hint hinted hinting hints hiring hiss
historically hitherto hits hitting hive hiving hoard hoarse holding homosexuality honestly honesty honorary honored honoring honoured honouring hooked
hooking hoot hoped hopeful hopefully hopeless hopelessly hoping horde hordes horizontal horizontally horrendous horrendously horribly horrid horrific
horrified horrifies horrify horrifying horsed hostile housed housing hove hugely humane humanity humbly humorous humour hunted hunting hurting
husbanded hydrogen hyphen hypocrisy hypocrite hypocritical hypothesis hypothetical hysterical idealistic ideally identical identically identification
identified identifier identifiers identifying ideological ideology idiom idiosyncratic idiot idiotic idiots idle ignorance ignorant ignored ignoring
ikon ikons illegally illiterate illogical illusion illustrate illustrated illustrates illustrating illustration illustrations imaginary imagination
imaginative imagined imagining imbalance imbed imbedded imbedding imbeds immature immense immensely imminent immoral immortal immune impair impaired
impairing impairs impend impended impending impends imperative imperfect imperial impersonal implausible implement implementation implementations
implemented implementing implements implication implications implicit implicitly implied implies imply implying importance importantly importing
impose imposed imposes imposing impractical impress impressed impresses impressing impression impressions imprison imprisoned imprisoning imprisons
improbable improvement improvements improving impulse inability inaccessible inaccuracies inaccuracy inaccurate inadequate inadvertently inane
inappropriate incapable incarnation incentive incidence incidental incidentally inclination incline inclined inclines inclining inclose inclosed
incloses inclosing including inclusion incoherent incoming incompatible incompetence incompetent incomplete incomprehensible inconsistencies
inconsistency inconsistent inconvenience inconvenienced inconveniences inconveniencing inconvenient incorporate incorporated incorporates
incorporating incorrectly increased increasing increasingly incredibly increment incur incurred incurring incurs indefensible indefinite indefinitely
indent independently indeterminate indexed indexing indicate indicated indicates indicating indication indications indicative indicator indicators
indictment indirect indirection indirectly indistinguishable individually induce induced induces inducing induction indulge indulged indulges
indulging ineffective inefficiency inefficient inequality inertia inevitable inevitably inexperienced infallible infamous infantile infect infecting
infects infelicity infer inference inferior inferiority infinite infinitely infinity inflexible inflict influenced influencing influential informally
informational informative informed informing infrastructure infrequent infringement ingenious inhabit inhabitant inhabiting inhabits inhaled inherent
inherently inherit inheritance inherited inheriting inherits inhibit inhibited inhibiting inhibition inhibits initialisation initialise initialised
initialises initialising initialization initialize initialized initializes initializing initially initiate initiated initiates initiating initiative
injure injures injuring injustice innocence innovation innovative input inputs inputted inputting inquired inquiring insane insensitive insert
inserted inserting insertion inserts insidious insight insignificant insisted insistence insisting insofar inspected inspecting inspiration inspire
inspires inspiring instal install installation installations installed installing installs instals instinct institution institutions instruct
instructed instructing instructs instrumental insufficient insulted insulting intact intake integer integers integral integrate integrated integrates
integrating integration integrity intellect intellectual intelligent intended intending intensely intensity intensive intent intentional intentionally
inter interact interacted interacting interaction interactions interactive interactively interacts intercourse interestingly interface interfaced
interfaces interfacing interfered interference interfering interim intermittent internally interpretation interpretations interpreted interpreting
interrogate interrupt interrupted interrupting interruption interruptions interrupts interval intervals intervene intervened intervenes intervening
intervention interviewed interviewing intimate intrinsic intrinsically introduced introducing introductory intuitive invading invalid invalidate
invaluable invariably invented inventing invention inventions inventor inverse invert inverted inverting inverts investigate investigated investigates
investigating investigation investigations inviting invoke invoked invokes invoking involve involvement involves involving irate ironic irony
irrational irrelevant irrespective irresponsible irritate irritated irritates irritating irritation isolate isolates isolating isolation issued
issuing jack jammed jamming jams jargon jellies jelly jerk jest joined joining jointly joked joking jolly judged judgement judgements judging judgment
judgments jumped jumping junction junior jury justifiable justifiably justification justified justifies justify justifying juvenile keeper keeping
kernel keyed keying keystroke keystrokes keyword keywords kicked kicking kidded kidding kidnap kidnaped kidnaping kidnapping kidnaps killer killing
kindness kits knight knocked knocking knowing labeled labeling labelled labelling labs lacked lacking laddered lager lags lain lander landing laps
larger lark lasted lasting laughed laughing launched launching lavatory laying layout lays laziness leach leaded leadership leading leaky leaned
leaning leant leap learning learnt leaved leaving lectured lecturer lecturers lecturing leek legally legendary legible legislation legitimate
legitimately leisure lending lengthy lenient lent lesser lest lethal letting liability liable liaison libel liberal liberties liberty licenced
licencing licensing licked lies lifted lifting lighted lightest lighting lightly lightning lightninged lightnings liked likelihood likewise liking
limb limbs limitation limiting linear lined linguistic lining linkage linking lisp listed listener listening listing listings liter literal literally
literary literate litre lived livest living loaded loader loading locate located locates locating locket locking loft logged logging logically logo
logs looking loop loophole loops loosely loosing lops lorries lorry losing louder loudest loudly lousy loved lover loving lowered lowering lowest
lucked ludicrous ludicrously lugs lunatic lurk lurked lurking lurks lust luvs lying lyric macintosh madness magical magnetic magnitude mailed mailing
mainframe mainframes mainstream maintained maintaining maintenance maize maker makers making malfunction malicious managed management managing mandate
mane mangle mangled mangles mangling mania manifestation manifestly manifesto manipulate manipulated manipulates manipulating manipulation manned
manning manpower mans manually manufactured manufacturing mapped mapping maps margin marginal marginally margins marital marked marker markers
marketed marketing marking marrying marvellous massing massive massively matching mate mathematical mathematically mathematician mathematicians
matrices matrix matrixes maximise maximize maze meaningful meaningless meantime measured measurement measurements measuring mechanical mechanism
mechanisms mediaeval mediation meeting meetings megabyte megabytes melody memorable mended mending mentality mentally mentioning mercury merged
merging merit merits messed messing metaphor metric metro metros mice microcomputer microcomputers microprocessor midday midnight mien mighty migrate
migrated migrates migrating mildly mileage million millions mimic minded minding mindless mined minimalist minimise minimize mining miraculous
miscellaneous misdirect misdirected misdirecting misdirects miserable miserably misery misfortune misguide misguided misguides misguiding misinterpret
misinterpreted misinterpreting misinterprets misleading misled misplace misplaced misplaces misplacing misprint misread misreading misreads
misrepresent misrepresented misrepresenting misrepresents missed missing mission missions mistakenly mistaking mistook misunderstand misunderstanding
misunderstands misunderstood misuse misusing mixing mnemonic moan moaned moaning moans mock modeled modeling modelings modelled modelling modellings
moderately moderation modification modifications modified modifies modify modifying module modules mole molecular molecule molecules momentarily
momentum monarch monitor monitored monitoring monitors monochrome monopoly monster monsters morality morally moron morons mortal mortality mortals
mortared mothered motherly motivate motivated motivates motivating motivation motive motives motor motorcycled motors motto mould mount mounted
mounting mounts moved moving muck mucked mucking mucks muddle muddled muddles muddling mugger mugs multiplication multiplied multiplying mumble
mundane murderer murdering mussing mutter muttered muttering mutters mutual mutually mysterious mysteriously mystic mythical nailed nailing naive
nameless naming narrative narrower narrowest nastier nastiest nasty nationally naughty nearer neatly necessarily necessity necked needing needless
needlessly needy negate neglecting negligible negotiable negotiated negotiating nested nesting nett netts networked networking neural newcomer
newcomers newer newest newsletter newsletters nicely nicer nicest nick nicked nicking nickname nicknames nicks nite nites node nodes noes nominal
nominally nominate nominates nominating nonetheless noose normality nosey nostalgia nosy notable notably notation noted noticeable noticeably noticed
noticing notification notified notifying noting notion notions notorious notwithstanding noun nouns novelty novice novices nuisance null numbered
numbering numbest numeral numerals numeric numerical obeyed obeying objected objecting objection objectionable objections objective obligation obliged
obliging obnoxious obscene obscure obscured obscures obscuring obscurity observation observations observed observer observers observing obsess
obsessed obsesses obsessing obsession obsolete obstruct obstructed obstructing obstructs obtainable obtained obtaining occasional occupying occurred
occurrence occurrences occurring oddly odds offence offences offender offenders offending offering offerings offhand officially offset offsets
offsetting offspring offsprings oily older omission omissions omit omits omitted omitting ones oneself ongoing onus opening openly operated operating
operational oppose opposed opposes opposing oppress oppressed oppresses oppressing oppression opted optic optical optimal optimisation optimise
optimised optimises optimising optimistic optimization optimize optimized optimizes optimizing optimum opting optionally opts opus opuses orbit
orbital orchestral ordered ordering organised organiser organisers organising organizing orient orientate orientated orientates orientating oriented
orienting orients originally originate originated originates originating originator outcome outcomes outcry outdated outgoing outlined outlining
output outputs outrage outraged outrageous outrages outraging outright outset outstanding outweigh outweighs overcame overcoming overdraft overdue
overflow overhead overheads overlap overload overloaded overloading overloads overlong overlooked overlooking overly overnight overprice overprices
overpricing overridden override overrides overriding overrode overtime overtone overtones overwhelm overwhelmed overwhelming overwhelms overwriting
overwritten owed owes owing owning owns ozone pacifier packaged packaging packet packets packing padded padding pads paged paging painful painfully
painless painting paintings pall palls panicked pans pant paperback paradise paradox paragraph paragraphs parameter parameters paranoia paranoid
paraphrase parentheses parenthesis parity parking parochial parody parse parsed parses parsing partial partially participant participants participate
participated participates participating particle particles partition partitioned partitioning partitions partnered passer passing passionate passive
pasted patched patching patent pathetic patiently patronise patronised patronises patronising patronize patronized patronizes patronizing paused
pausing payed paying payment pays peasant peasants pecked pedal pedant pedantic pedantry pedants peer peers pence pended pending pends penguin pennies
penny pens perceive perceived perceives perceiving percentage perception perfection perfectly performed performing periodic periodically peripheral
peripherals permanently permissible permitting perpetual persecute persecutes persecuting persist persistent personally personnel perspective
persuaded persuading persuasion peruse perverse petty phantasies phantasy phased phasing phenomena philosopher philosophers philosophical philosophies
philosophy phoenix phoned phoney phoning phony photographic phrased phrasing physic physically physicist physicists physics physiology pickaxed
picketed picking pilly pinched pinching pinked pins pipeline piston pitfall pitfalls placates placed placing plagued plaguing plainly planetary planks
planning planted planting plastered plastering plausible played playing plea pleas pleasantly pleased pleasing plot plots plotted plotter plotting
ploy plugged plugging plus poetic pointedly pointer pointers pointing pointless poisoning poke polar policed polished polishing politeness politically
poll pollie polls polo polynomial pompous poorer poorest pope popped popping pops populace popularity populate populates populating poring pornography
portability ported porting portray portrayed portraying portrays pose posed poses posing positioned positioning positively possessed possessing posted
posting postmaster postponing postscript postulate potential potentially poured pouring powerful powering practicable practically practiced practicing
practise practised practises practising pragmatic praying preached preaching precaution precede preceded precedence precedent precedes preceding
precisely precision predecessor predecessors predictable predicted predicting prediction predictions predominantly preface preferring prefix prefixed
prefixes prefixing prejudiced prejudicing preliminary premature prematurely premise premises premiss premisses premium preparing prerequisite
prescribe prescribed prescribes prescribing presented presenting presently preserving pressed pressing pressured presumably presume presumed presumes
presuming pretended pretending pretentious prevail prevalent prevented preventing preview previewer previously prevue pricing primarily prime primes
primitive primitives principally principle principles printing printout printouts prise prises privatisation privatization privilege privileged
privileges privileging probabilities probability proceeded proceeding proceedings processed processing processor processors proclaim producing
productive productivity profitable profound programed programer programers programing programmable programmed programmer programmers programming
progressed progressing prohibit prohibiting prohibits projected projecting projection proliferation prolong prolonged prolonging prolongs prominent
promising promoted promoting prompted prompting promptly prone pronoun pronouncing proportion proportional proportions proposed proposing proposition
proprietary prose prosecute prosecuted prosecutes prosecuting prosecution prospect prospective prospects protecting protocol protocols prototype
proved proven providing proving provision provisional provocative provoke provoked provokes provoking proximity pseudo psychological psychologist
psychologists psychology publicise publicised publicises publicising publicity publicize publicized publicizes publicizing publisher publishers
publishing pudding pulled pulling pulp pumped pumping punch punched punches punching punctuation punishing puns punt punts purchasing purees purely
purge purity pursed pursue pursued pursues pursuing pursuit pushed pushing puts putt putted putting putts puzzled puzzling python qualification
qualifications qualifier qualifiers qualifying quantum quest questionable questioned questioning questionnaire queued queueing queuing quibble quieter
quietest quitted quitting quotation quotations quoted quoting rabid raced racial racing racket racquet radar radical radically radius raffle rage
rained raining raised raising rampant randomly rang ranged ranging rant ranted ranting rants rarer rarest rasped rated rating ratio rational rationale
rationally ratios rattle rattled rattles rattling rave raved raves raving reaching reacted reacting reactionary reactor readable readership readily
reading readings realisation realised realising realization realized realizing realm realms reaped rearrange rearranged rearranges rearranging
reasoned reasoning reassure reassured reassures reassuring rebuilding recall recalled recalling recalls receiver receiving recipient recipients
reckless reckon reckoned reckoning reckons reclaim recognisable recognise recognised recognises recognising recognition recognizable recognizing
recollection recommending reconcile reconsider recorder recording recordings recovering recreational recruit recruited recruiting recruitment recruits
rectangle rectangular rectified rectifies rectify rectifying recursion recursive recycling redefine redefined redefines redefining redirect reduced
reducing redundancy redundant referenced referencing referendum referred referring refine refined refines refining reflected reflecting reflex reform
reformat reformed reforming reforms refrain refresh refreshed refreshes refreshing refusing refute regain regarded regarding regardless registering
regrettably regretted regretting reinstate reinstated reinstates reinstating reiterate rejecting rejection relating relativity relaxing relay
releasing relevance reliability reliably relied relieved relieving relocation reluctance reluctant reluctantly relying remainder remaining remarkably
remarked remarking remembered remembering reminded reminding reminiscent remotely removal removing renamed renaming rend render rendered rendering
renders rending rendition rends renewing repairing repeatable repeating repent repertoire repetition repetitive rephrase replacing replied replying
reporting representation representations represented representing reproduce reproduced reproduces reproducing reproduction repulsive requesting
requiring requisite reread rereading rereads resemblance resemble resembled resembles resembling resent reserving reset resets resetting reside
resides resign resignation resigned resigning resigns resolve resolved resolves resolving resorted resorting respectable respecting respective
respectively respond responded responding responds restart restarted restarting restarts restaurant restaurants resting restoring restrain restrained
restraining restrains restricting restrictive resulted resulting resuming resurrection retain retained retaining retains retiring retract retrieval
retrieve retrieved retrieves retrieving returning reuse revealed revealing revelation revenue reverse reversed reverses reversing revert reviewed
reviewer reviewers reviewing revised revising revision revolt revolted revolting revolts rewrite rewrites rewriting rewritten rewrote rhetorical rhyme
ribbon richer richest ridded ridding ridiculously riding rids rifled rightly rigid rigorous ringed ringing ripped ripping rips rising risked risking
roam robust rolled rolling roomy roped rotate rotated rotates rotating rotation rounded rounding rout routed routinely routing routs rows rubs ruffle
ruining ruled ruling rumored rumoring rumoured rumouring rune rung running runs rushed rushing sacked sacking sacrificed sacrificing sadden saddened
saddening saddens saga sailed sailing sake saki salesman sampled sampling sane sanity sarcasm sarcastic satire satires satirise satisfaction
satisfactorily satisfactory satisfying saving savings saying scabbed scaled scaling scandal scanned scanning scare scares scaring scarlet scattering
scenario scenarios sceptical scheduler scheduling scheme schemes scientifically scope scored scoring scotch scrap scrapped scrapping scraps scratched
scratching scream screamed screaming screams screwed screwing scrolled scrolling scum sealing seams searching secondary seconded seconding secondly
secretly sector seeing seeking seemed seeming seemingly segment segments selecting selective selectively selfish selling semantic semantics sender
sending sensation sensible sensibly sentenced sentencing sentient sentiment sentimental sentiments separating separator separators sequence sequences
sequential serial seriously seriousness serving sets setting settings settling sever severer severity severs sexist sexuality sexually sexy shack
shaken shaking shaky shaping shareholder shareholders sharing sharply shedding sheer shelve shifted shifting shined shining shipping shocked shocking
shone shoon shooting shopped shopping shortened shortening shorthand shortly shouldered shouted shouting shove showing shuck shutdown shutting sicken
sickened sickening sickens sided sideways siding sigh sighted sighting sigma signaled signaling signalled signalling significantly signing silicon
sillier silliest similarities similarity similarly simpler simplest simplicity simplified simplifies simplify simplifying simplistic simulate
simulated simulates simulating simulation simultaneous simultaneously sincerely sine sinful singing singular singularly sinister sinking sins sisterly
siting sits sitter sitting situate situates situating sized sizing skeptical skipping slabbed slag slapped slash sleeping sliced slicing slid sliding
slighter slightest slings slipping slogan sloped slopped sloppy slotted slowed slower slowest slowing smaller smallish smash smashed smashes smashing
smelly smelts smiled smiling smites smith smoking smoko smoothly smoulder smug snag snaked sneak sneaked sneaking sneaks sneaky snider sniff snipped
snobbery snuck sober socialism socialist socially socked solely solicitor solicitors solved solving someplace sons sooner soonest sophisticate
sophisticated sophisticates sophisticating sopped sordid sorted sorting sought sounded sounding soundtrack spaced spacing spatial spats spatted spay
speaking specialise specialised specialises specialising specialize specialized specializes specializing specifically specification specifications
specified specifies specify specifying specimen spectrum speculate speculation sped speeded speedier speeding spelling spellings spelt spending sphere
spigot spike spilt spiraled spiralled spited spitted spitting splat splint splitting spoiling spoilt spokesman sponsoring spontaneous spontaneously
spoof spool sported spottier spotting spout spouted spouts sprang spreading springing sprinted sprung spur spurious squared squaring squash squashed
squashes squashing squeeze squeezed squeezes squeezing stabled stack stacks stagger staggered staggering staggers staircase stake stale stamping
stance standardise standardised standardises standardising standardize standardized standardizes standardizing standing standpoint stared staring
stark starred starring starter starters starting startle startled startles startling starve starved starves starving stated stater static stating
stationary statistic statistical staying steadily stealing steered steering stepped stepping stereo stereotype stereotypes sterling sticking stilled
stimulate stimulated stimulates stimulating stimulation stingers stingy stinks stints stirred stirring stomached stoop stooped stopper stoppered
stopping storey storeys storing straggling straightforward strain strainer strains strand strangely strangest strapped stressing stretched stretching
striking stringent stringier stripped stripping stript strive strode stroked stronger strove struck structured structuring struggled struggling
stubbed studying stuffing stumble stumbled stumbles stumbling stun stunned stunning stuns stunt stupider stupidity subjected subjecting subjective
submission submitted submitting subroutine subroutines subsequent subsequently subset subsidiary subsidise subsidised subsidises subsidising subsidize
subsidized subsidizes subsidizing substantial substantially substitute substituted substitutes substituting substitution subtle subtleties subtlety
subtly succeeded succeeding successful succession successive successor sued sues sufferer sufferers suffering suffice sufficiently suffix suggesting
suicidal suing suitability suitably suited suiting summarise summarised summarises summarising summarize summarized summarizes summarizing summed
summing sums sundry sung sunlight superficial superficially superfluous superiority supernatural supervise supervised supervises supervising
supervision supervisions supervisor supervisors supplement supplementary supplied supplier suppliers supplying supporting supposedly supposing
suppress suppressed suppresses suppressing suppression supreme surplus surprising surrounding surroundings surviving susceptible suspecting suspend
suspending suspends suspension suspiciously sustain sustained sustaining sustains swabbed swallowing swamped swamping swapped swapping swearing
sweating sweeping swellest swilled swilling swills swimming switching swore sworn symmetric symmetry sympathetic sympathise sympathize symphonies
symphony syndrome synonym synonymous synonyms syntactic syntactically syntax synthesis synthesiser synthesizer systematic tabs tabulates tack tacked
tacking tackle tackled tackles tackling tacks tactic tactical tactics tactless tailored tailoring taker takers taking talc talented talking tangent
tangling tapped tasteless tasting taxation taxpayer taxpayers teaching teared tearing technically technological tedious telling temptation tempting
tended tendencies tendency tending tenet tens tentative tentatively tenth termed terminally terminate terminated terminates terminating termination
terminator terming terminology terrifies terrify terrifying terse testing textual thanked thankful thankfully thanking thee theological theology
theorem theorems theoretical theoretically theorise thereabouts thereafter thereby therein thereof thesis thickness thieve thinking thirst
thoroughfare thoroughfares thoroughly thou thous threatening threshold throughput throwing thrust thrusting thrusts tidied tidying tieing tightens
tightly timed timer timescale timing tins tint tipis tipsy tiresome tiring toad toggle token tokens tolerated tolerating tome tongued tons topical
tops torched tore toss totally touchier touching traced tracing tracked tracking trading traditionally trailed trailing training tramped transcript
transferring transform transformation transformed transforming transforms transient translating transmission transmissions transmit transmits
transmitted transmitter transmitters transmitting transparent transporting trapper trapping trashcan traveling travelings travelling travellings tread
treating tremendous tremendously trifle trigger triggered triggering triggers trilogy trinity triple tripos tripped trivia trivial trivially trolly
troop trouser truing truncate truncated truncates truncating trusting trusty trying tuned tuning turned turning turnround turntable tutorial twister
twisting typeset typesets typesetting typewriter typically typing ultimately unaffected unambiguous unauthorised unauthorized unavoidable unaware
unbalanced unbearable unbelievably unbiased unbiassed uncertain uncertainty unchanged unclear unconnected unconvincing undefined underestimate undergo
undergoes undergoing undergone undergraduate undergraduates underlain underlay underlie underlies underline underlined underlines underlining
underlying understandable understanding undertaken undertaking undertook underwent undesirable undid undo undocumented undoes undoing undone
undoubtedly unduly uneasy unexpectedly unexplained unfamiliar unfortunate unfounded unhelpful unified unifies uniformly unify unifying unimportant
uninteresting uniquely uniting universally unjustified unload unlocking unlucky unnatural unnecessarily unobtainable unpopular unpredictable unread
unreadable unrealistic unreasonable unrelated unsafer unsatisfactory unseen unset unsolicited unsound unspecified unsuccessful unsupported unsure
unsuspecting untidy unto untrue unusable unused unusually unwanted unwelcome unwilling unwise unworkable upbringing updating upgrading upsetting urged
urgency urging useable usefully usefulness uses utter utterly vacuum vaguely valued valuing valve valves vandalism vane vanish vanished vanishes
vanishing vans variable variables variance variant variants variation variations varied varying vastly vector vectors vein velocity vend vended vender
vending vends venture verbally verbatim verbose verifying versatile versus vertically viable vicar vice vicinity vicious video viewer viewing
vigorously vile vinyl violently virtually vise vises visiting visually vocal voluntarily voluntary volunteered volunteering voting vouch waded wading
waffle waiting waked waking walking wandered wandering wanting ward warmed warming warp warped warping warps warrant warranty wars wartime wary
washing wasteful wasting watching watery waved waving weakness weaknesses weaponry wearing weary weasel weasels wedded wedding weds weer welcoming
wets wetted wetter wetting whatsoever whence whereas whereby whereupon whim wholeheartedly wholly whoop whoops widespread widest wildly willed willing
willingly winded winding windowing winning wins wiped wiping wired wiring wiry wiser wisest wishing wisp withdrawing withdrew witnessed witnessing
witty wive wizard wombat wonderful wonderfully wondering wondrous worded wording workable working workings workload workstation workstations worrying
worthless wrapper wrappers wrapping wrapt wrath wrecked wrecker wrecking wren wrest wretched wriest writing writings writs wrongly yawn yeti zeroes
""".split())


def is_plain_english(word: str) -> bool:
    """"Help" sounds like "حلب", and "last" like "الست"."""
    return word in COMMON_WORDS or is_english_word(word)
