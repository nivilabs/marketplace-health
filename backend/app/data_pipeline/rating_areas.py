"""Per-state county -> geographic rating area.

Premiums in the Rate PUF are per rating area, so a household's ZIP must
resolve to a rating area: ZIP -> county (CMS /counties/by/zip) -> rating
area (here). Each state files its own rating-area geography with CMS, by
county, 3-digit ZIP, or MSA — county so far for every state we've added.

Sources: CMS CCIIO "<State> Geographic Rating Areas" pages
(cms.gov/CCIIO/Programs-and-Initiatives/Health-Insurance-Market-Reforms/<xx>-gra).
Each state's county count is asserted at import against the US Census county
count for that state, so a typo or missing county fails loudly at startup
rather than silently mispricing a ZIP.
"""

import re

# area number -> counties (as named by CMS, without the " County" suffix)
_TX_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Brown", "Callahan", "Coleman", "Comanche", "Eastland", "Fisher", "Haskell", "Jones",
        "Kent", "Mitchell", "Nolan", "Runnels", "Scurry", "Shackelford", "Stephens", "Stonewall",
        "Taylor", "Throckmorton"],
    2: ["Armstrong", "Briscoe", "Carson", "Castro", "Childress", "Collingsworth", "Dallam",
        "Deaf Smith", "Donley", "Gray", "Hall", "Hansford", "Hartley", "Hemphill", "Hutchinson",
        "Lipscomb", "Moore", "Ochiltree", "Oldham", "Parmer", "Potter", "Randall", "Roberts",
        "Sherman", "Swisher", "Wheeler"],
    3: ["Bastrop", "Blanco", "Burnet", "Caldwell", "Fayette", "Hays", "Lee", "Llano", "Travis",
        "Williamson"],
    4: ["Angelina", "Hardin", "Houston", "Jasper", "Jefferson", "Nacogdoches", "Newton", "Orange",
        "Polk", "Sabine", "San Augustine", "San Jacinto", "Shelby", "Trinity", "Tyler"],
    5: ["Cameron", "Kenedy", "Willacy"],
    6: ["Brazos", "Burleson", "Grimes", "Leon", "Madison", "Milam", "Robertson", "Washington"],
    7: ["Aransas", "Bee", "Jim Wells", "Kleberg", "Live Oak", "Nueces", "Refugio", "San Patricio"],
    8: ["Collin", "Dallas", "Ellis", "Hunt", "Kaufman", "Navarro", "Rockwall"],
    9: ["Brewster", "Culberson", "El Paso", "Hudspeth", "Jeff Davis", "Presidio"],
    10: ["Galveston", "Harris"],
    11: ["Bell", "Coryell", "Hamilton", "Lampasas", "Mills", "San Saba"],
    12: ["Duval", "Jim Hogg", "McMullen", "Webb", "Zapata"],
    13: ["Gregg", "Harrison", "Marion", "Panola", "Rusk", "Upshur"],
    14: ["Bailey", "Cochran", "Crosby", "Dickens", "Floyd", "Garza", "Hale", "Hockley", "King",
         "Lamb", "Lubbock", "Lynn", "Motley", "Terry", "Yoakum"],
    15: ["Brooks", "Hidalgo", "Starr"],
    16: ["Andrews", "Borden", "Crane", "Dawson", "Ector", "Gaines", "Glasscock", "Howard", "Loving",
         "Martin", "Midland", "Pecos", "Reeves", "Terrell", "Upton", "Ward", "Winkler"],
    17: ["Coke", "Concho", "Crockett", "Irion", "Kimble", "Mason", "McCulloch", "Menard", "Reagan",
         "Schleicher", "Sterling", "Sutton", "Tom Green"],
    18: ["Atascosa", "Bandera", "Bexar", "Comal", "Dimmit", "Edwards", "Frio", "Gillespie",
         "Gonzales", "Guadalupe", "Kendall", "Kerr", "Kinney", "La Salle", "Maverick", "Medina",
         "Real", "Uvalde", "Val Verde", "Wilson", "Zavala"],
    19: ["Cooke", "Fannin", "Grayson"],
    20: ["Bowie", "Camp", "Cass", "Delta", "Franklin", "Hopkins", "Lamar", "Morris", "Red River",
         "Titus"],
    21: ["Anderson", "Cherokee", "Henderson", "Rains", "Smith", "Van Zandt", "Wood"],
    22: ["Calhoun", "DeWitt", "Goliad", "Jackson", "Karnes", "Lavaca", "Victoria"],
    23: ["Bosque", "Falls", "Freestone", "Hill", "Limestone", "McLennan"],
    24: ["Archer", "Baylor", "Clay", "Cottle", "Foard", "Hardeman", "Jack", "Knox", "Montague",
         "Wichita", "Wilbarger", "Young"],
    25: ["Denton", "Erath", "Hood", "Johnson", "Palo Pinto", "Parker", "Somervell", "Tarrant",
         "Wise"],
    26: ["Austin", "Brazoria", "Colorado", "Fort Bend", "Matagorda", "Waller", "Wharton"],
    27: ["Chambers", "Liberty", "Montgomery", "Walker"],
}

# Florida: one rating area per county, numbered alphabetically (so, unlike
# Texas's irregular grouping, area number is just the county's alphabetical
# rank). Source: CMS CCIIO "Florida Geographic Rating Areas" (fl-gra).
_FL_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Alachua"], 2: ["Baker"], 3: ["Bay"], 4: ["Bradford"], 5: ["Brevard"],
    6: ["Broward"], 7: ["Calhoun"], 8: ["Charlotte"], 9: ["Citrus"], 10: ["Clay"],
    11: ["Collier"], 12: ["Columbia"], 13: ["Desoto"], 14: ["Dixie"], 15: ["Duval"],
    16: ["Escambia"], 17: ["Flagler"], 18: ["Franklin"], 19: ["Gadsden"], 20: ["Gilchrist"],
    21: ["Glades"], 22: ["Gulf"], 23: ["Hamilton"], 24: ["Hardee"], 25: ["Hendry"],
    26: ["Hernando"], 27: ["Highlands"], 28: ["Hillsborough"], 29: ["Holmes"], 30: ["Indian River"],
    31: ["Jackson"], 32: ["Jefferson"], 33: ["Lafayette"], 34: ["Lake"], 35: ["Lee"],
    36: ["Leon"], 37: ["Levy"], 38: ["Liberty"], 39: ["Madison"], 40: ["Manatee"],
    41: ["Marion"], 42: ["Martin"], 43: ["Miami-Dade"], 44: ["Monroe"], 45: ["Nassau"],
    46: ["Okaloosa"], 47: ["Okeechobee"], 48: ["Orange"], 49: ["Osceola"], 50: ["Palm Beach"],
    51: ["Pasco"], 52: ["Pinellas"], 53: ["Polk"], 54: ["Putnam"], 55: ["Santa Rosa"],
    56: ["Sarasota"], 57: ["Seminole"], 58: ["St. Johns"], 59: ["St. Lucie"], 60: ["Sumter"],
    61: ["Suwannee"], 62: ["Taylor"], 63: ["Union"], 64: ["Volusia"], 65: ["Wakulla"],
    66: ["Walton"], 67: ["Washington"],
}

# Arizona: 7 multi-county rating areas. Source: CMS CCIIO "Arizona
# Geographic Rating Areas" (az-gra). Confirmed still federal-platform via
# live /plans/search before adding (2027: 104 plans for a Maricopa ZIP) —
# unlike GA, which turned out to have moved to its own exchange.
_AZ_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Mohave", "Coconino", "Apache", "Navajo"],
    2: ["Yavapai"],
    3: ["La Paz", "Yuma"],
    4: ["Maricopa"],
    5: ["Pinal", "Gila"],
    6: ["Pima", "Santa Cruz"],
    7: ["Graham", "Greenlee", "Cochise"],
}

# Wyoming: MSAs+1 — Natrona and Laramie each get their own area, every
# other county is lumped into area 3. Source: CMS CCIIO "Wyoming
# Geographic Rating Areas" (wy-gra). Confirmed federal-platform live.
_WY_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Natrona"],
    2: ["Laramie"],
    3: ["Albany", "Big Horn", "Campbell", "Carbon", "Converse", "Crook", "Fremont", "Goshen",
        "Hot Springs", "Johnson", "Lincoln", "Niobrara", "Park", "Platte", "Sheridan", "Sublette",
        "Sweetwater", "Teton", "Uinta", "Washakie", "Weston"],
}

# Delaware: single statewide rating area, all 3 counties. Source: CMS
# CCIIO "Delaware Geographic Rating Areas" (de-gra). Confirmed
# federal-platform live.
_DE_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Kent", "New Castle", "Sussex"],
}

# New Hampshire: single statewide rating area, all 10 counties. Source:
# CMS CCIIO "New Hampshire Geographic Rating Areas" (nh-gra). Confirmed
# federal-platform live.
_NH_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Rockingham", "Strafford", "Hillsborough", "Belknap", "Carroll", "Cheshire", "Coos",
        "Grafton", "Merrimack", "Sullivan"],
}

# Alabama: 13 rating areas. Source: CMS CCIIO "Alabama Geographic Rating
# Areas" (al-gra). Confirmed federal-platform live.
_AL_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Calhoun"],
    2: ["Lee"],
    3: ["Bibb", "Blount", "Chilton", "Jefferson", "St. Clair", "Shelby", "Walker"],
    4: ["Russell"],
    5: ["Lawrence", "Morgan"],
    6: ["Geneva", "Henry", "Houston"],
    7: ["Colbert", "Lauderdale"],
    8: ["Etowah"],
    9: ["Limestone", "Madison"],
    10: ["Mobile"],
    11: ["Autauga", "Elmore", "Lowndes", "Montgomery"],
    12: ["Greene", "Hale", "Tuscaloosa"],
    13: ["Baldwin", "Barbour", "Bullock", "Butler", "Chambers", "Cherokee", "Choctaw", "Clarke",
         "Clay", "Cleburne", "Coffee", "Conecuh", "Coosa", "Covington", "Crenshaw", "Cullman",
         "Dale", "Dallas", "DeKalb", "Escambia", "Fayette", "Franklin", "Jackson", "Lamar", "Macon",
         "Marion", "Marengo", "Marshall", "Monroe", "Perry", "Pickens", "Pike", "Randolph", "Sumter",
         "Talladega", "Tallapoosa", "Washington", "Wilcox", "Winston"],
}

# Mississippi: 6 rating areas. Source: CMS CCIIO "Mississippi Geographic
# Rating Areas" (ms-gra). Confirmed federal-platform live.
_MS_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Tunica", "Tate", "Marshall", "DeSoto"],
    2: ["Benton", "Tippah", "Union", "Pontotoc", "Lee", "Itawamba"],
    3: ["Warren", "Madison", "Hinds", "Rankin", "Copiah", "Simpson"],
    4: ["Lamar", "Forrest", "Perry", "Greene", "Pearl River", "Jones"],
    5: ["Stone", "George", "Hancock", "Harrison", "Jackson"],
    6: ["Adams", "Alcorn", "Amite", "Attala", "Bolivar", "Calhoun", "Carroll", "Chickasaw",
        "Choctaw", "Claiborne", "Clarke", "Clay", "Coahoma", "Covington", "Franklin", "Grenada",
        "Holmes", "Humphreys", "Issaquena", "Jasper", "Jefferson", "Jefferson Davis", "Kemper",
        "Lafayette", "Lauderdale", "Lawrence", "Leake", "Leflore", "Lincoln", "Lowndes", "Marion",
        "Monroe", "Montgomery", "Neshoba", "Newton", "Noxubee", "Oktibbeha", "Panola", "Pike",
        "Prentiss", "Quitman", "Scott", "Sharkey", "Smith", "Sunflower", "Tallahatchie",
        "Tishomingo", "Walthall", "Washington", "Wayne", "Webster", "Wilkinson", "Winston",
        "Yalobusha", "Yazoo"],
}

# South Carolina: one rating area per county, numbered alphabetically (like
# Florida). Source: CMS CCIIO "South Carolina Geographic Rating Areas"
# (sc-gra). Confirmed federal-platform live.
_SC_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Abbeville"], 2: ["Aiken"], 3: ["Allendale"], 4: ["Anderson"], 5: ["Bamberg"],
    6: ["Barnwell"], 7: ["Beaufort"], 8: ["Berkeley"], 9: ["Calhoun"], 10: ["Charleston"],
    11: ["Cherokee"], 12: ["Chester"], 13: ["Chesterfield"], 14: ["Clarendon"], 15: ["Colleton"],
    16: ["Darlington"], 17: ["Dillon"], 18: ["Dorchester"], 19: ["Edgefield"], 20: ["Fairfield"],
    21: ["Florence"], 22: ["Georgetown"], 23: ["Greenville"], 24: ["Greenwood"], 25: ["Hampton"],
    26: ["Horry"], 27: ["Jasper"], 28: ["Kershaw"], 29: ["Lancaster"], 30: ["Laurens"],
    31: ["Lee"], 32: ["Lexington"], 33: ["McCormick"], 34: ["Marion"], 35: ["Marlboro"],
    36: ["Newberry"], 37: ["Oconee"], 38: ["Orangeburg"], 39: ["Pickens"], 40: ["Richland"],
    41: ["Saluda"], 42: ["Spartanburg"], 43: ["Sumter"], 44: ["Union"], 45: ["Williamsburg"],
    46: ["York"],
}

# Utah: 6 rating areas. Source: CMS CCIIO "Utah Geographic Rating Areas"
# (ut-gra). Confirmed federal-platform live.
_UT_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Cache", "Rich"],
    2: ["Box Elder", "Morgan", "Weber"],
    3: ["Davis", "Salt Lake", "Summit", "Tooele", "Wasatch"],
    4: ["Utah"],
    5: ["Iron", "Washington"],
    6: ["Beaver", "Carbon", "Daggett", "Duchesne", "Emery", "Garfield", "Grand", "Juab", "Kane",
        "Millard", "Piute", "San Juan", "Sanpete", "Sevier", "Uintah", "Wayne"],
}

# Louisiana: 8 rating areas, by parish. Source: CMS CCIIO "Louisiana
# Geographic Rating Areas" (la-gra). Confirmed federal-platform live.
_LA_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Orleans", "St. Bernard", "Plaquemines", "Jefferson", "St. Charles", "St. John the Baptist",
        "St. James", "St. Tammany"],
    2: ["Lafourche", "Terrebonne", "Assumption"],
    3: ["Lafayette", "St. Martin", "St. Mary", "Iberia", "Vermillion", "Acadia", "St. Landry",
        "Evangeline"],
    4: ["Cameron", "Jefferson Davis", "Calcasieu", "Allen", "Beauregard"],
    5: ["East Baton Rouge", "West Baton Rouge", "Iberville", "Pointe Coupee", "West Feliciana",
        "East Feliciana", "Ascension", "Livingston", "St. Helena", "Tangipahoa", "Washington"],
    6: ["Rapides", "Vernon", "Avoyelles", "Concordia", "Catahoula", "La Salle", "Grant", "Winn"],
    7: ["Ouachita", "East Carroll", "West Carroll", "Madison", "Tensas", "Franklin", "Richland",
        "Morehouse", "Caldwell", "Jackson", "Lincoln", "Union"],
    8: ["Bossier", "Caddo", "Webster", "Claiborne", "Bienville", "Red River", "De Soto",
        "Natchitoches", "Sabine"],
}

# Oklahoma: 5 rating areas. Source: CMS CCIIO "Oklahoma Geographic Rating
# Areas" (ok-gra). Confirmed federal-platform live.
_OK_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Le Flore", "Sequoyah"],
    2: ["Comanche"],
    3: ["Canadian", "Cleveland", "Grady", "Lincoln", "Logan", "McClain", "Oklahoma"],
    4: ["Creek", "Okmulgee", "Osage", "Pawnee", "Rogers", "Tulsa", "Wagoner"],
    5: ["Adair", "Alfalfa", "Atoka", "Beaver", "Beckham", "Blaine", "Bryan", "Caddo", "Carter",
        "Cherokee", "Choctaw", "Cimarron", "Coal", "Cotton", "Craig", "Custer", "Delaware", "Dewey",
        "Ellis", "Garfield", "Garvin", "Grant", "Greer", "Harmon", "Harper", "Haskell", "Hughes",
        "Jackson", "Jefferson", "Johnston", "Kay", "Kingfisher", "Kiowa", "Latimer", "Love", "Major",
        "Marshall", "Mayes", "McCurtain", "McIntosh", "Murray", "Muskogee", "Noble", "Nowata",
        "Okfuskee", "Ottawa", "Payne", "Pittsburg", "Pontotoc", "Pottawatomie", "Pushmataha",
        "Roger Mills", "Seminole", "Stephens", "Texas", "Tillman", "Washington", "Washita", "Woods",
        "Woodward"],
}

# Tennessee: 8 rating areas. Source: CMS CCIIO "Tennessee Geographic
# Rating Areas" (tn-gra). Confirmed federal-platform live.
_TN_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Carter", "Greene", "Hancock", "Hawkins", "Johnson", "Sullivan", "Unicoi", "Washington"],
    2: ["Anderson", "Blount", "Campbell", "Claiborne", "Cocke", "Grainger", "Hamblen", "Jefferson",
        "Knox", "Loudon", "Monroe", "Morgan", "Roane", "Scott", "Sevier", "Union"],
    3: ["Bledsoe", "Bradley", "Franklin", "Grundy", "Hamilton", "Marion", "McMinn", "Meigs", "Polk",
        "Rhea", "Sequatchie"],
    4: ["Cheatham", "Davidson", "Montgomery", "Robertson", "Rutherford", "Sumner", "Trousdale",
        "Williamson", "Wilson"],
    5: ["Benton", "Carroll", "Chester", "Crockett", "Decatur", "Dyer", "Gibson", "Hardeman",
        "Hardin", "Henderson", "Henry", "Lake", "Madison", "McNairy", "Obion", "Weakley"],
    6: ["Fayette", "Haywood", "Lauderdale", "Shelby", "Tipton"],
    7: ["Cannon", "Clay", "Cumberland", "DeKalb", "Fentress", "Jackson", "Macon", "Overton",
        "Pickett", "Putnam", "Smith", "Van Buren", "Warren", "White"],
    8: ["Bedford", "Coffee", "Dickson", "Giles", "Hickman", "Houston", "Humphreys", "Lawrence",
        "Lewis", "Lincoln", "Marshall", "Maury", "Moore", "Perry", "Stewart", "Wayne"],
}

# North Carolina: 16 rating areas. Source: CMS CCIIO "North Carolina
# Geographic Rating Areas" (nc-gra). Confirmed federal-platform live.
_NC_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Avery", "Buncombe", "Cherokee", "Clay", "Graham", "Haywood", "Henderson", "Jackson",
        "McDowell", "Macon", "Madison", "Mitchell", "Polk", "Rutherford", "Swain", "Transylvania",
        "Yancey"],
    2: ["Alexander", "Burke", "Caldwell", "Iredell", "Catawba"],
    3: ["Alleghany", "Ashe", "Watauga", "Wilkes"],
    4: ["Anson", "Cabarrus", "Mecklenburg", "Rowan", "Stanly", "Union"],
    5: ["Cleveland", "Gaston", "Lincoln"],
    6: ["Davidson", "Davie", "Forsyth", "Stokes", "Surry", "Yadkin"],
    7: ["Guilford", "Randolph", "Rockingham"],
    8: ["Montgomery", "Moore"],
    9: ["Bladen", "Cumberland", "Harnett", "Hoke", "Richmond", "Robeson", "Sampson", "Scotland"],
    10: ["Granville", "Vance", "Warren"],
    11: ["Alamance", "Caswell", "Chatham", "Durham", "Lee", "Orange", "Person"],
    12: ["Bertie", "Camden", "Chowan", "Currituck", "Gates", "Halifax", "Hertford", "Martin",
         "Northampton", "Pasquotank", "Perquimans"],
    13: ["Franklin", "Johnston", "Wake"],
    14: ["Edgecombe", "Greene", "Nash", "Pitt", "Wilson", "Wayne"],
    15: ["Brunswick", "Columbus", "Duplin", "New Hanover", "Onslow", "Pender"],
    16: ["Beaufort", "Carteret", "Craven", "Dare", "Hyde", "Jones", "Pamlico", "Tyrrell",
         "Washington", "Lenoir"],
}

# Kansas: 7 rating areas. Source: CMS CCIIO "Kansas Geographic Rating
# Areas" (ks-gra). Confirmed federal-platform live.
_KS_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Leavenworth", "Wyandotte", "Johnson", "Miami"],
    2: ["Marshall", "Nemaha", "Brown", "Doniphan", "Pottawatomie", "Jackson", "Atchison",
        "Wabaunsee", "Shawnee", "Jefferson", "Lyon", "Osage", "Douglas", "Franklin", "Coffey",
        "Anderson", "Linn"],
    3: ["Jewell", "Republic", "Washington", "Mitchell", "Cloud", "Clay", "Riley", "Lincoln",
        "Ottawa", "Ellsworth", "Saline", "Dickinson", "Geary", "Morris"],
    4: ["Cheyenne", "Rawlins", "Decatur", "Norton", "Phillips", "Smith", "Sherman", "Thomas",
        "Sheridan", "Graham", "Rooks", "Osborne", "Wallace", "Logan", "Gove", "Trego", "Ellis",
        "Russell", "Greeley", "Wichita", "Scott", "Lane", "Ness", "Rush", "Barton"],
    5: ["Hamilton", "Kearny", "Finney", "Hodgeman", "Pawnee", "Stafford", "Stanton", "Grant",
        "Haskell", "Gray", "Ford", "Edwards", "Kiowa", "Pratt", "Morton", "Stevens", "Seward",
        "Meade", "Clark", "Comanche", "Barber"],
    6: ["Rice", "Reno", "Kingman", "Harper", "McPherson", "Harvey", "Sedgwick", "Sumner", "Marion",
        "Butler", "Cowley", "Chase", "Greenwood", "Elk", "Chautauqua", "Wilson", "Montgomery"],
    7: ["Woodson", "Allen", "Neosho", "Labette", "Bourbon", "Crawford", "Cherokee"],
}

# Nebraska: 4 rating areas. Source: CMS CCIIO "Nebraska Geographic Rating
# Areas" (ne-gra). Confirmed federal-platform live.
_NE_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Burt", "Dodge", "Douglas", "Sarpy", "Saunders", "Thurston", "Washington"],
    2: ["Cass", "Fillmore", "Gage", "Jefferson", "Johnson", "Lancaster", "Nemaha", "Otoe", "Pawnee",
        "Richardson", "Saline", "Seward", "Thayer", "York"],
    3: ["Adams", "Antelope", "Blaine", "Boone", "Boyd", "Buffalo", "Butler", "Cedar", "Clay",
        "Colfax", "Cuming", "Custer", "Dakota", "Dawson", "Dixon", "Franklin", "Furnas", "Garfield",
        "Gosper", "Greeley", "Hall", "Hamilton", "Harlan", "Holt", "Howard", "Kearney", "Keya Paha",
        "Knox", "Loup", "Madison", "Merrick", "Nance", "Nuckolls", "Phelps", "Pierce", "Platte",
        "Polk", "Rock", "Sherman", "Stanton", "Valley", "Wayne", "Webster", "Wheeler"],
    4: ["Arthur", "Banner", "Box Butte", "Brown", "Chase", "Cherry", "Cheyenne", "Dawes", "Deuel",
        "Dundy", "Frontier", "Garden", "Grant", "Hayes", "Hitchcock", "Hooker", "Keith", "Kimball",
        "Lincoln", "Logan", "McPherson", "Morrill", "Perkins", "Red Willow", "Scotts Bluff",
        "Sheridan", "Sioux", "Thomas"],
}

# Missouri: 10 rating areas. Source: CMS CCIIO "Missouri Geographic
# Rating Areas" (mo-gra). St. Louis City is an independent city, a
# county-equivalent CMS labels "Saint Louis City" (not an abbreviation).
# Confirmed federal-platform live.
_MO_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Atchison", "Nodaway", "Holt", "Andrew", "Buchanan", "Worth", "Gentry", "DeKalb", "Clinton",
        "Harrison", "Daviess", "Caldwell", "Ray", "Mercer", "Grundy", "Livingston", "Carroll"],
    2: ["Putnam", "Sullivan", "Linn", "Schuyler", "Adair", "Macon", "Scotland", "Knox", "Shelby",
        "Clark", "Lewis", "Marion", "Ralls", "Pike"],
    3: ["Platte", "Clay", "Jackson", "Cass"],
    4: ["Bates", "Vernon", "Lafayette", "Johnson", "Henry", "Saint Clair", "Saline", "Pettis",
        "Benton"],
    5: ["Chariton", "Randolph", "Monroe", "Howard", "Boone", "Audrain", "Cooper", "Morgan", "Camden",
        "Moniteau", "Cole", "Miller", "Callaway", "Osage", "Maries", "Montgomery", "Gasconade"],
    6: ["Lincoln", "Warren", "Saint Charles", "Saint Louis", "Saint Louis City", "Franklin",
        "Jefferson", "Washington", "Saint Francois", "Sainte Genevieve"],
    7: ["Barton", "Jasper", "Newton", "McDonald"],
    8: ["Cedar", "Dade", "Lawrence", "Barry", "Hickory", "Polk", "Greene", "Christian", "Stone",
        "Taney", "Dallas", "Laclede", "Webster", "Wright", "Douglas", "Ozark"],
    9: ["Pulaski", "Phelps", "Crawford", "Texas", "Dent", "Reynolds", "Iron", "Shannon", "Carter",
        "Howell", "Oregon", "Ripley"],
    10: ["Perry", "Madison", "Bollinger", "Cape Girardeau", "Wayne", "Butler", "Stoddard", "Scott",
         "Mississippi", "New Madrid", "Pemiscot", "Dunklin"],
}

# Arkansas: 7 rating areas. Source: CMS CCIIO "Arkansas Geographic
# Rating Areas" (ar-gra). Confirmed federal-platform live.
_AR_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Cleburne", "Lonoke", "Pulaski", "Yell", "Conway", "Perry", "Saline", "Faulkner", "Pope",
        "Van Buren", "Grant", "Prairie", "White"],
    2: ["Clay", "Fulton", "Jackson", "Randolph", "Woodruff", "Craighead", "Greene", "Lawrence",
        "Sharp", "Crittenden", "Independence", "Mississippi", "Saint Francis", "Cross", "Izard",
        "Poinsett", "Stone"],
    3: ["Baxter", "Madison", "Washington", "Benton", "Marion", "Boone", "Newton", "Carroll",
        "Searcy"],
    4: ["Clark", "Pike", "Garland", "Hot Spring", "Montgomery"],
    5: ["Arkansas", "Cleveland", "Jefferson", "Phillips", "Ashley", "Dallas", "Lee", "Bradley",
        "Desha", "Lincoln", "Chicot", "Drew", "Monroe"],
    6: ["Calhoun", "Lafayette", "Ouachita", "Columbia", "Little River", "Sevier", "Hempstead",
        "Miller", "Union", "Howard", "Nevada"],
    7: ["Crawford", "Scott", "Polk", "Franklin", "Sebastian", "Johnson", "Logan"],
}

# Indiana: 17 rating areas. Source: CMS CCIIO "Indiana Geographic Rating
# Areas" (in-gra). Confirmed federal-platform live.
_IN_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Lake", "LaPorte", "Porter"],
    2: ["Elkhart", "Kosciusko", "Marshall", "St. Joseph", "Starke"],
    3: ["Adams", "DeKalb", "Huntington", "LaGrange", "Noble", "Steuben", "Wabash", "Wells",
        "Whitley"],
    4: ["Allen"],
    5: ["Benton", "Jasper", "Newton", "Warren", "White"],
    6: ["Cass", "Fulton", "Howard", "Miami", "Pulaski"],
    7: ["Carroll", "Clinton", "Fountain", "Montgomery", "Putnam", "Tippecanoe", "Tipton"],
    8: ["Blackford", "Delaware", "Grant", "Jay", "Randolph"],
    9: ["Clay", "Parke", "Sullivan", "Vermillion", "Vigo"],
    10: ["Boone", "Hendricks", "Hamilton", "Marion", "Morgan", "Shelby"],
    11: ["Fayette", "Hancock", "Henry", "Madison", "Union", "Wayne"],
    12: ["Bartholomew", "Decatur", "Jackson", "Jennings", "Rush"],
    13: ["Brown", "Johnson", "Lawrence", "Monroe", "Owen"],
    14: ["Dearborn", "Franklin", "Ohio", "Ripley", "Switzerland"],
    15: ["Daviess", "Dubois", "Greene", "Knox", "Martin", "Orange", "Perry", "Pike", "Spencer"],
    16: ["Clark", "Crawford", "Floyd", "Harrison", "Jefferson", "Scott", "Washington"],
    17: ["Gibson", "Posey", "Vanderburgh", "Warrick"],
}

# Iowa: 7 rating areas. Source: CMS CCIIO "Iowa Geographic Rating Areas"
# (ia-gra). Confirmed federal-platform live.
_IA_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Boone", "Calhoun", "Carroll", "Greene", "Grundy", "Hamilton", "Hardin", "Marshall",
        "Poweshiek", "Story", "Tama", "Webster"],
    2: ["Dallas", "Jasper", "Madison", "Marion", "Polk", "Warren"],
    3: ["Buena Vista", "Cherokee", "Clay", "Crawford", "Dickinson", "Ida", "Lyon", "Monona",
        "O'Brien", "Osceola", "Palo Alto", "Plymouth", "Pocahontas", "Sac", "Sioux", "Woodbury"],
    4: ["Adair", "Adams", "Audubon", "Cass", "Clarke", "Decatur", "Fremont", "Guthrie", "Harrison",
        "Mills", "Montgomery", "Page", "Pottawattamie", "Ringgold", "Shelby", "Taylor", "Union"],
    5: ["Appanoose", "Davis", "Des Moines", "Henry", "Jefferson", "Keokuk", "Lee", "Louisa",
        "Lucas", "Mahaska", "Monroe", "Muscatine", "Van Buren", "Wapello", "Washington", "Wayne"],
    6: ["Benton", "Black Hawk", "Buchanan", "Cedar", "Clayton", "Clinton", "Delaware", "Dubuque",
        "Iowa", "Jackson", "Johnson", "Jones", "Linn", "Scott"],
    7: ["Allamakee", "Bremer", "Butler", "Cerro Gordo", "Chickasaw", "Emmet", "Fayette", "Floyd",
        "Franklin", "Hancock", "Howard", "Humboldt", "Kossuth", "Mitchell", "Winnebago",
        "Winneshiek", "Worth", "Wright"],
}

# Ohio: 17 rating areas. Source: CMS CCIIO "Ohio Geographic Rating Areas"
# (oh-gra). Confirmed federal-platform live. ("Gallia" confirmed via live
# CMS /counties/by/zip — the CCIIO extraction misspelled it "Galia".)
_OH_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Williams", "Fulton", "Lucas", "Defiance", "Henry", "Wood"],
    2: ["Paulding", "Putnam", "Hancock", "Van Wert", "Allen", "Hardin", "Mercer", "Auglaize"],
    3: ["Darke", "Shelby", "Miami", "Champaign", "Clark", "Preble", "Montgomery", "Greene"],
    4: ["Butler", "Warren", "Hamilton"],
    5: ["Clinton", "Highland", "Clermont", "Brown", "Adams"],
    6: ["Ottawa", "Sandusky", "Erie", "Seneca", "Huron", "Wyandot"],
    7: ["Crawford", "Richland"],
    8: ["Marion", "Morrow"],
    9: ["Logan", "Union", "Delaware", "Knox", "Licking", "Franklin", "Madison", "Fairfield",
        "Pickaway", "Fayette"],
    10: ["Ross", "Vinton", "Pike", "Jackson", "Scioto", "Lawrence", "Gallia"],
    11: ["Lorain", "Cuyahoga", "Lake", "Geauga", "Ashtabula"],
    12: ["Ashland", "Medina", "Summit", "Portage"],
    13: ["Trumbull", "Mahoning", "Columbiana"],
    14: ["Wayne", "Holmes"],
    15: ["Stark", "Carroll"],
    16: ["Coshocton", "Tuscarawas", "Harrison", "Jefferson", "Muskingum", "Guernsey", "Belmont",
         "Perry", "Morgan", "Noble", "Monroe"],
    17: ["Hocking", "Athens", "Washington", "Meigs"],
}

# Michigan: 16 rating areas. Source: CMS CCIIO "Michigan Geographic
# Rating Areas" (mi-gra). Confirmed federal-platform live.
_MI_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Monroe", "Wayne"],
    2: ["Macomb", "Oakland"],
    3: ["St. Clair"],
    4: ["Lenawee", "Washtenaw", "Livingston"],
    5: ["Lapeer", "Genesee", "Shiawassee"],
    6: ["Huron", "Sanilac", "Tuscola"],
    7: ["Clinton", "Eaton", "Hillsdale", "Ingham", "Jackson"],
    8: ["Arenac", "Gratiot", "Saginaw", "Bay"],
    9: ["Berrien", "St. Joseph", "Cass", "Van Buren"],
    10: ["Branch", "Calhoun", "Kalamazoo"],
    11: ["Allegan", "Barry"],
    12: ["Ionia", "Kent", "Lake", "Mason", "Mecosta", "Montcalm", "Muskegon", "Newaygo", "Oceana",
         "Osceola", "Ottawa"],
    13: ["Gladwin", "Clare", "Isabella", "Midland"],
    14: ["Antrim", "Benzie", "Charlevoix", "Emmet", "Grand Traverse", "Manistee", "Kalkaska",
         "Missaukee", "Wexford", "Leelanau"],
    15: ["Alcona", "Alpena", "Cheboygan", "Chippewa", "Crawford", "Iosco", "Mackinac", "Montmorency",
         "Ogemaw", "Oscoda", "Otsego", "Presque Isle", "Roscommon"],
    16: ["Alger", "Baraga", "Delta", "Dickinson", "Gogebic", "Houghton", "Iron", "Keweenaw", "Luce",
         "Marquette", "Menominee", "Ontonagon", "Schoolcraft"],
}

# Wisconsin: 16 rating areas. Source: CMS CCIIO "Wisconsin Geographic
# Rating Areas" (wi-gra). Confirmed federal-platform live.
_WI_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Milwaukee"],
    2: ["Dane"],
    3: ["Polk", "St. Croix", "Pierce"],
    4: ["Dunn", "Pepin", "Chippewa", "Eau Claire"],
    5: ["Douglas", "Bayfield", "Ashland", "Burnett", "Washburn", "Sawyer"],
    6: ["Buffalo", "Trempealeau", "Jackson", "La Crosse", "Monroe"],
    7: ["Vernon", "Crawford", "Grant", "Iowa", "LaFayette"],
    8: ["Barron", "Rusk", "Price", "Taylor", "Clark"],
    9: ["Racine", "Kenosha"],
    10: ["Lincoln", "Marathon", "Wood", "Portage"],
    11: ["Waupaca", "Outagamie", "Waushara", "Winnebago", "Calumet", "Fond du Lac", "Sheboygan",
         "Dodge"],
    12: ["Washington", "Ozaukee", "Waukesha"],
    13: ["Iron", "Vilas", "Oneida", "Forest", "Florence", "Langlade"],
    14: ["Green", "Rock", "Walworth", "Jefferson", "Columbia"],
    15: ["Juneau", "Adams", "Marquette", "Green Lake", "Richland", "Sauk"],
    16: ["Marinette", "Oconto", "Menominee", "Shawano", "Brown", "Manitowoc", "Kewaunee", "Door"],
}

# Montana: 4 rating areas. Source: CMS CCIIO "Montana Geographic Rating
# Areas" (mt-gra). Confirmed federal-platform live.
_MT_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Carbon", "Musselshell", "Stillwater", "Sweet Grass", "Yellowstone"],
    2: ["Broadwater", "Cascade", "Chouteau", "Deer Lodge", "Gallatin", "Jefferson", "Judith Basin",
        "Lewis and Clark", "Silver Bow", "Teton"],
    3: ["Flathead", "Lake", "Missoula"],
    4: ["Beaverhead", "Big Horn", "Blaine", "Carter", "Custer", "Daniels", "Dawson", "Fallon",
        "Fergus", "Garfield", "Glacier", "Golden Valley", "Granite", "Hill", "Liberty", "Lincoln",
        "Madison", "McCone", "Meagher", "Mineral", "Park", "Petroleum", "Phillips", "Pondera",
        "Powder River", "Powell", "Prairie", "Ravalli", "Richland", "Roosevelt", "Rosebud",
        "Sanders", "Sheridan", "Toole", "Treasure", "Valley", "Wheatland", "Wibaux"],
}

# West Virginia: 11 rating areas. Source: CMS CCIIO "West Virginia
# Geographic Rating Areas" (wv-gra). Confirmed federal-platform live.
_WV_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Braxton", "Calhoun", "Clay", "Fayette", "Greenbrier", "Nicholas", "Roane"],
    2: ["Kanawha"],
    3: ["Boone", "Lincoln", "Logan", "McDowell", "Mingo", "Wyoming"],
    4: ["Mercer", "Monroe", "Raleigh", "Summers"],
    5: ["Cabell", "Mason", "Putnam", "Wayne"],
    6: ["Berkeley", "Jefferson"],
    7: ["Grant", "Hampshire", "Hardy", "Mineral", "Morgan", "Pendleton"],
    8: ["Doddridge", "Gilmer", "Lewis", "Marion", "Monongalia", "Wetzel"],
    9: ["Barbour", "Harrison", "Pocahontas", "Preston", "Randolph", "Taylor", "Tucker", "Upshur",
        "Webster"],
    10: ["Jackson", "Pleasants", "Ritchie", "Tyler", "Wirt", "Wood"],
    11: ["Brooke", "Hancock", "Marshall", "Ohio"],
}

# Hawaii: single statewide rating area, all 5 counties. Source: CMS
# CCIIO "Hawaii Geographic Rating Areas" (hi-gra). Confirmed
# federal-platform live.
_HI_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Honolulu", "Hawaii", "Maui", "Kalawao", "Kauai"],
}

# North Dakota: 4 rating areas. Source: CMS CCIIO "North Dakota
# Geographic Rating Areas" (nd-gra). "Traill" is the official county
# spelling (the CCIIO extraction had "Trail", missing a letter).
# Confirmed federal-platform live.
_ND_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Burleigh", "Morton"],
    2: ["Cass"],
    3: ["Grand Forks"],
    4: ["Adams", "Barnes", "Benson", "Billings", "Bottineau", "Bowman", "Burke", "Cavalier",
        "Dickey", "Divide", "Dunn", "Eddy", "Emmons", "Foster", "Golden Valley", "Grant", "Griggs",
        "Hettinger", "Kidder", "LaMoure", "Logan", "McHenry", "McIntosh", "McKenzie", "McLean",
        "Mercer", "Mountrail", "Nelson", "Oliver", "Pembina", "Pierce", "Ramsey", "Ransom",
        "Renville", "Richland", "Rolette", "Sargent", "Sheridan", "Sioux", "Slope", "Stark",
        "Steele", "Stutsman", "Towner", "Traill", "Walsh", "Ward", "Wells", "Williams"],
}

# South Dakota: 4 rating areas. Source: CMS CCIIO "South Dakota
# Geographic Rating Areas" (sd-gra). Confirmed federal-platform live.
_SD_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Harding", "Butte", "Perkins", "Ziebach", "Haakon", "Jackson", "Bennett", "Oglala Lakota",
        "Fall River", "Custer", "Pennington", "Lawrence", "Meade", "Jones", "Mellette", "Todd"],
    2: ["Lake", "Moody", "McCook", "Minnehaha", "Turner", "Lincoln", "Clay", "Union"],
    3: ["Corson", "Dewey", "Campbell", "Walworth", "Potter", "McPherson", "Edmunds", "Faulk",
        "Brown", "Spink", "Marshall", "Roberts", "Day", "Grant", "Codington", "Clark", "Hamlin",
        "Deuel", "Brookings", "Kingsbury", "Beadle"],
    4: ["Stanley", "Lyman", "Tripp", "Gregory", "Sully", "Hughes", "Hyde", "Hand", "Buffalo",
        "Jerauld", "Sanborn", "Miner", "Brule", "Aurora", "Davison", "Hanson", "Douglas",
        "Charles Mix", "Hutchinson", "Bon Homme", "Yankton"],
}


def _normalize(county_name: str) -> str:
    """Normalize a CMS county name ('Travis County') to a lookup key ('travis').

    CMS is inconsistent about "Saint"/"St."/"St" across states and even
    within one state's own /counties/by/zip responses (confirmed live: FL
    returns "Saint Johns", IN returns "St Joseph" with no period) — found
    when FL's crosswalk (hand-entered as "St. Johns"/"St. Lucie") silently
    failed to match, leaving those two counties unpriceable in prod with no
    error. Collapsing all three spellings to "st " here, instead of trying
    to match CMS's spelling per state, makes that whole bug class
    impossible rather than something to catch one county at a time."""
    name = county_name.strip().lower().replace(".", "")
    name = re.sub(r"\bsaint\b", "st", name)
    if name.endswith(" county"):
        name = name[: -len(" county")]
    return " ".join(name.split())


def _build_crosswalk(area_counties: dict[int, list[str]], expected_count: int, state: str) -> dict[str, int]:
    crosswalk: dict[str, int] = {}
    for area, counties in area_counties.items():
        for c in counties:
            crosswalk[_normalize(c)] = area
    assert len(crosswalk) == expected_count, (
        f"expected {expected_count} {state} counties, got {len(crosswalk)}"
    )
    return crosswalk


# state -> {normalized county name -> rating area number}
_STATE_COUNTY_TO_AREA: dict[str, dict[str, int]] = {
    "TX": _build_crosswalk(_TX_AREA_COUNTIES, 254, "TX"),
    "FL": _build_crosswalk(_FL_AREA_COUNTIES, 67, "FL"),
    "AZ": _build_crosswalk(_AZ_AREA_COUNTIES, 15, "AZ"),
    "WY": _build_crosswalk(_WY_AREA_COUNTIES, 23, "WY"),
    "DE": _build_crosswalk(_DE_AREA_COUNTIES, 3, "DE"),
    "NH": _build_crosswalk(_NH_AREA_COUNTIES, 10, "NH"),
    "AL": _build_crosswalk(_AL_AREA_COUNTIES, 67, "AL"),
    "MS": _build_crosswalk(_MS_AREA_COUNTIES, 82, "MS"),
    "SC": _build_crosswalk(_SC_AREA_COUNTIES, 46, "SC"),
    "UT": _build_crosswalk(_UT_AREA_COUNTIES, 29, "UT"),
    "LA": _build_crosswalk(_LA_AREA_COUNTIES, 64, "LA"),
    "OK": _build_crosswalk(_OK_AREA_COUNTIES, 77, "OK"),
    "TN": _build_crosswalk(_TN_AREA_COUNTIES, 95, "TN"),
    "NC": _build_crosswalk(_NC_AREA_COUNTIES, 100, "NC"),
    "KS": _build_crosswalk(_KS_AREA_COUNTIES, 105, "KS"),
    "NE": _build_crosswalk(_NE_AREA_COUNTIES, 93, "NE"),
    "MO": _build_crosswalk(_MO_AREA_COUNTIES, 115, "MO"),
    "AR": _build_crosswalk(_AR_AREA_COUNTIES, 75, "AR"),
    "IN": _build_crosswalk(_IN_AREA_COUNTIES, 92, "IN"),
    "IA": _build_crosswalk(_IA_AREA_COUNTIES, 99, "IA"),
    "OH": _build_crosswalk(_OH_AREA_COUNTIES, 88, "OH"),
    "MI": _build_crosswalk(_MI_AREA_COUNTIES, 83, "MI"),
    "WI": _build_crosswalk(_WI_AREA_COUNTIES, 72, "WI"),
    "MT": _build_crosswalk(_MT_AREA_COUNTIES, 56, "MT"),
    "WV": _build_crosswalk(_WV_AREA_COUNTIES, 55, "WV"),
    "HI": _build_crosswalk(_HI_AREA_COUNTIES, 5, "HI"),
    "ND": _build_crosswalk(_ND_AREA_COUNTIES, 53, "ND"),
    "SD": _build_crosswalk(_SD_AREA_COUNTIES, 66, "SD"),
}


#  Alaska rates by 3-digit ZIP prefix, not county (CMS CCIIO "Alaska
# Geographic Rating Areas", ak-gra) — the one state so far that isn't
# county-based. Confirmed against the live 2027 Rate PUF (exactly
# "Rating Area 1/2/3", same label format as every county-based state).
_AK_ZIP3_TO_AREA: dict[str, int] = {"995": 1, "996": 2, "997": 2, "998": 3, "999": 3}


def rating_area_for_county(state: str, county_name: str, zip_code: str | None = None) -> str | None:
    """Return the Rate-PUF rating-area label (e.g. 'Rating Area 10') for a
    county, or None if the state isn't loaded yet.

    `zip_code` is only used for ZIP3-rated states (currently just AK) —
    every other state ignores it and rates by county_name as usual.
    """
    if state == "AK":
        area = _AK_ZIP3_TO_AREA.get((zip_code or "")[:3])
        return f"Rating Area {area}" if area else None

    crosswalk = _STATE_COUNTY_TO_AREA.get(state)
    if crosswalk is None:
        return None
    area = crosswalk.get(_normalize(county_name))
    return f"Rating Area {area}" if area else None
