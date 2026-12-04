"""Source-backed pairs for the local portrait evaluation. No live scripts are imported."""
import csv
from pathlib import Path
import re

from build_portrait_dataset import ARCHIVE, CENTERS

FULL='full-scan-20261201-031312'
D8='dismantle8b-20261203-000956'
CARDS='cards-ocr-20261204-0302'
CARDS2='cards2-20261204-0316'
# Transcribed from the original title crops, keyed by verified name group, NOT portrait group.
NAMES='''銘黃金閃・萊昂內爾
元素操縱者・迪亞布羅
碑紋騎士・奧丁
機械原龍・烏拉諾斯
光盾守衛
翱翔銀翼・科雷
迷失者的聖炎・巴哈姆特
皮亞沙
暗鐮守衛
韶光仙獸・年
卿雲護庇・蒼璧
許願燈
唁魂學者・瓦利
破損的女戰神守護石像
勇氣
羅伊・馬斯坦古
終極青銅仙女座・瞬
星辰之理・蘇因
不屈鴻志・孫策
獵皮艷妖・西施
莉莎・霍克愛
貴族伊莉莎白
攻城者・阿姆士唐
執拗聖盾・忒提斯
斯露德
諾爾維
雙子座・撒卡
霸業魔政・曹操
歸回星哈雷・妮可
冥血吞蝕・維洛妮卡
妮可
約定盟誓・索貝克
命序解構・瑪努恩
智火解析・恩莉兒
奇玄泰
維克托・沃克・格林
拉娜・帕蒂爾
法芙尼爾
不懼的鬼戰士
機鎧岑寂・阿爾法
編號1125・沙迪
編號0017・艾絲翠
待勢騰龍・布魯克
死靈魔導安多
全局洞察・史賓賽
琳叩斯
蓮花洞雙童・金角與銀角
華麗爆裂・惠惠
破損的海神守護石像
戰偶・皮諾曹
混沌之翼・路西法
夏日豔花・烏蘇拉
捕風酋長
木靈歌姬・妍
熾炎歌姬・希
若冰歌姬・妍
惡魔巴風特'''.splitlines()


def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))


def position(x,y):
    c=min(range(5),key=lambda i:abs(CENTERS[i]-x)); r=round((y-552)/209)
    if abs(CENTERS[c]-x)>3 or not 0<=r<=6 or abs(552+209*r-y)>10: raise ValueError(f'Unregistered top grid: {x},{y}')
    return c,r


def held(directory, key):
    log=(directory/'actions.log').read_text(encoding='utf-8')
    hits=re.findall(rf"\| {key} \| hold \['swipe', (\d+), (\d+), (\d+), (\d+), 900\] \| ([^\n]+)",log)
    if len(hits)!=1 or hits[0][:2]!=hits[0][2:4]: raise ValueError(f'Unverified detail pair: {key}')
    x,y,_,_,note=hits[0]; col,row=position(int(x),int(y))
    return dict(grid=directory/(key+'-before.png'), detail=directory/(key+'-after.png'),col=col,row=row,slot=str(1+5*row+col)),note


def archive_pairs():
    full=ARCHIVE/FULL; slots={r['slot']:r for r in table(full/'slots.csv')}; pairs=[]; by_slot={}
    for rec in table(full/'verified-duplicates.csv'):
        slot=rec['slot']; s=slots[slot]; col=(int(slot)-1)%5
        if int(s['x_in_450px_preview'])!=14+88*col: raise ValueError(f'Wrong preview column for slot {slot}')
        y=round((int(s['y'])+34)*2.4)
        # In a scrolled frame, slots.csv supplies the actual top edge in 450px-preview coordinates.
        pair=dict(grid=full/f"{int(s['frame']):03}.png",detail=full/rec['detail screenshot'],layout='popup',col=col,
                  row=max(0,min(6,round((y-552)/209))),center_y=y,slot=slot,verified_name=NAMES[int(rec['verified name group'])-1],
                  source=f"{FULL}/verified-duplicates.csv slot {slot}; {rec['name crop']}")
        pairs.append(pair); by_slot[slot]=pair
    yield FULL,pairs
    pairs=[]; d=ARCHIVE/D8
    for x,y,slot in re.findall(r'\| tap (\d+),(\d+) select verified slot(\d+)',(d/'actions.log').read_text(encoding='utf-8')):
        col,row=position(int(x),int(y)); ref=by_slot[slot]
        # This run has no same-pass details. The log identifies the old slot. These queries are test-only.
        pairs.append(dict(ref,grid=d/'002-after.png',col=col,row=row,center_y=None,test_only=True,
                          source=f'{D8}/actions.log: verified slot {slot}; '+ref['source']))
    yield D8,pairs
    pair,_=held(ARCHIVE/CARDS,'05-detail'); yield CARDS,[dict(pair,verified_name='銀曉信徒',source='arena-task/CARDS-REPORT.md')]
    pairs=[]
    for i in range(1,11):
        p,note=held(ARCHIVE/CARDS2,f'd{i:02}')
        match=re.search(r'Read #(\d+) (貝貝豬|蘊魔晶寵|銀曉信徒),',note)
        if not match or match[1]!=p['slot']: raise ValueError(note)
        pairs.append(dict(p,verified_name=match[2],source=f'{CARDS2}/actions.log hold d{i:02}; arena-task/CARDS-2-REPORT.md'))
    yield CARDS2,pairs
