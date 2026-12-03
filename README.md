# GTA6 Clip Tool

Sirf **download + clipping + caption/hashtags**. Isme koi scheduling ya posting nahi hai.
Ye Clipping Farm ke engine se chalta hai: wahi moment picking, 9:16 edit (streamer upar, game neeche),
word-by-word captions, hook title aur AI caption. Iska data, database aur clips alag rehte hain,
isliye farm ki posting queue me kuch nahi jaata.

## celloDownloader (website, isi PC par)
Desktop par **celloDownloader** double-click karo. Browser me `http://127.0.0.1:8790` khulega, jisme 4 tabs hain:
- **Download Reels**: bahut saare links paste karo, folder ka naam do, quality chuno (Best / 1080p / 720p / Audio mp3).
- **Clip + Caption**: video ka link do, phir caption haan/nahi, kitne clips, voiceover, layout aur extra hashtags chuno.
- **Library**: bane hue clips browser me hi chalao, *Copy caption* dabao, *Save* se file download karo.
  Upar search box me folder, file ya caption ka koi shabd likho.
- **Settings**: common hashtags, AI hashtags, clips per video, caption ki bhasha... Agar Sheet connected hai to "Sheet abhi check karo" button bhi milega.

Upar **📁 Clips** aur **📁 Downloads** buttons folder seedha kholte hain. Job khatam hone par website alert deti hai
(notification ki permission do to Windows notification bhi).

Right side me **Jobs** panel hai, jo live progress dikhata hai (job par click karo to poora log khulta hai).
Browser tab band karo: koi kaam nahi chal raha ho to website **2 minute baad khud band** ho jayegi.
Koi kaam chal raha ho to wo poora hoga, uske baad band hogi. Website sirf isi PC se khulti hai (127.0.0.1).

## 3 tools

| Tool | Kaise chalao | Result kahan milega |
|---|---|---|
| **1. Sheet se clips + caption** | Google Sheet ke tab **Clip Videos** me link paste karo | Clips: `Clips\<date> <video>\`, captions + hashtags: tab **Clips + Captions** |
| **2. Reel / video download** | Desktop par **GTA6 Download Reels** double-click karo, link paste karo | `Downloads\<folder>\` |
| **3. Bulk reels** | Ek saath bahut saare links paste karo (shortcut me, ya Sheet ke tab **Download Reels** me) | Saare ek hi folder me |

Har clip folder me: `Clip NN.mp4`, `Clip NN - caption.txt`, `ALL CAPTIONS.txt`, `ALL CAPTIONS.csv` (Excel/Sheets) aur `clips.json`.

## Khud khulta hai, khud band hota hai
Koi program hamesha nahi chalta. Windows ka task **"GTA6 Clip Tool"** har 2 minute me sirf
2-3 second ke liye Sheet dekhta hai, aur wo bhi chupke se:
- Sheet me naya link nahi mila to turant band.
- Naya link mila to ek window khulti hai. Wo saare naye rows ka kaam karti hai, ek baar phir Sheet
  check karti hai, aur **15 sec baad khud band** ho jati hai.

Shortcuts (Desktop par bhi hain aur `D:\gta6-clip-tool` me bhi):
- **GTA6 Download Reels**: links paste karo, khali Enter dabao, phir folder ka naam do (ya khali chhod do).
- **GTA6 Clip Video**: lambi video ya stream ka link do, caption yes/no batao, extra hashtags do.
- **GTA6 Check Sheet Now**: 2 minute ka wait kiye bina Sheet abhi check karo.

## Google Sheet (ye aapka kaam hai, baaki sab ready hai)
1. Ek **nayi** Google Sheet banao (farm wali nahi).
2. **Share** karo, Editor access ke saath, is e-mail ko:
   farm ka Google *service account* e-mail (ye command batata hai: `cliptool.py doctor`)
3. Sheet ke link se ID copy karo: `docs.google.com/spreadsheets/d/`**`<YE HISSA>`**`/edit`
4. `D:\gta6-clip-tool\.env` kholo aur ID likho: `CLIPTOOL_SHEET_ID=<YE HISSA>`
5. Ek baar ye command chalao. Isse tabs ban jayenge:
   ```powershell
   D:\python-clipping-automation-farm\.venv\Scripts\python.exe D:\gta6-clip-tool\cliptool.py setup-sheet
   ```

### Tabs
**Clip Videos** (green column = aap bharte ho, grey column = tool bharta hai)

| Video Link | Caption (yes/no) | Hashtags for this video | Clips (how many) | Voiceover (yes/no) | Layout | Status | Clips Made | Folder |
|---|---|---|---|---|---|---|---|---|

- **Hashtags for this video**: is video ke har clip par ye extra hashtags lagenge.
- **Settings → common_hashtags**: ye hashtags **har clip par same** lagenge (default `#gta6 #gta6clips #gtavi #gta6india`).
- Status khali ho to row ka kaam hoga. Fail ho jaye to Status me `retry` likho.

**Clips + Captions**: har clip ki ek row: Hook, Title, Caption, Hashtags, **Copy this** (caption + hashtags ek saath), file path.

**Download Reels**: ek cell me ek link ho ya bahut saare. Jin rows me same *Folder name* hai, unke links ek hi folder me jayenge.

**Settings**: common_hashtags, add_ai_hashtags (yes = AI ke hashtags bhi), caption_default, clips_per_video,
caption_language (auto/hinglish/english), default_layout, voice_commentary, only_topic_videos (yes = jo video GTA 6 ki nahi hai use chhod do).

## Instagram
Instagram kabhi-kabhi login maangta hai. Tool Firefox ki cookies use karta hai (farm ki `.env` me
`YTDLP_COOKIES_FROM_BROWSER=firefox`). Bas Firefox me Instagram par login rehna chahiye.

## Problem aaye to
Sabse pehle `cliptool.py doctor` chalao. Ye har cheez ke aage OK ya !! dikhata hai.

| Problem | Kya karo |
|---|---|
| Kuch links fail ho gaye | Website ke Jobs me **↻ Failed links dobara** dabao. Jo pehle download ho chuke hain wo skip ho jayenge. |
| Instagram "login required" | Firefox me Instagram par login karo, phir Retry dabao |
| Clip edit me fail (`Insufficient memory`) | Farm aur Chrome ke tabs kam karo. Tool fail hua clip ek baar khud dobara banata hai. |
| Website nahi khul rahi | `logs\web_console.log` aur `logs\web_errors.log` dekho. Port 8790 koi aur program to nahi le raha? |
| Sheet ka link uthaya nahi gaya | Status column khali hona chahiye (ya `retry`). `logs\check_errors.log` dekho. |
| Har reel ka asli caption | Video ke saath `<video> - caption.txt` me hai, aur Library me bhi dikhta hai |

## Commands
```powershell
cd D:\gta6-clip-tool
D:\python-clipping-automation-farm\.venv\Scripts\python.exe cliptool.py doctor        # sab theek hai? check karo
D:\python-clipping-automation-farm\.venv\Scripts\python.exe cliptool.py download URL1 URL2 --folder "Naam"
D:\python-clipping-automation-farm\.venv\Scripts\python.exe cliptool.py process URL --clips 5 --hashtags "#extra"
D:\python-clipping-automation-farm\.venv\Scripts\python.exe cliptool.py uninstall     # auto-check band karo (install = wapas chalu)
D:\python-clipping-automation-farm\.venv\Scripts\python.exe cliptool.py web           # celloDownloader website
D:\python-clipping-automation-farm\.venv\Scripts\python.exe cliptool.py open          # Clips + Downloads folder kholo
D:\python-clipping-automation-farm\.venv\Scripts\python.exe -m tests.test_offline     # offline tests
D:\python-clipping-automation-farm\.venv\Scripts\python.exe -m tests.test_web         # website tests
```
