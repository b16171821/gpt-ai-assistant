# 空方策略優化（研究專區）
2026-12-27 台灣時間。研究結果不可直接作為實盤訊號。主升段、反一、原個股選股及3%最低達標淨利門檻不變。
 
## 台股
2016-12-23–2026-12-22；既有1,883股票池、2,435交易日。四個逐筆檔內225,283股票策略紀錄（70,781不同股票/訊號/進場日期組合），策略間重疊。固定20個進場可知條件 × 122原策略版本，再以原已成交的5種形態、6種出場與3種開盤條件作90組歷史K線重播，合計2,530組。重播核對1,447原交易中的1,419筆；28筆持有期含公司行動且無精確現金與分割時序，排除。不得把此條件重播稱為全市場原始行情重測。
`python bear/optimize_report.py` 由原倉庫的 CSV.GZ、shape-bars、rankings.json、regime.json、shapes.json 重建摘要、全組合 CSV 及機器用完整 JSON。需要 pandas、numpy。原資料日期已曾用於舊研究，訓練、驗證、測試皆為事後分期而非新的盲測。已成交模擬紀錄未重新建立被原策略排除的機會。保留原成本、以原滑價三倍壓力檢查，逐筆平均及日均平均、獲利因子、多年獲利；完整門檻見 optimization-ui.js 與程式。當下真實成本、券源、禁空、回補及價格限制另查，不能用歷史模擬價格當成交價。
 
## 道瓊百年（收盤序列代理）
1926-12-24–2026-12-24，全部約百年。以歷史每日指數收盤作型態類比，不是個股的日內OHLC或可交易指數。七種收盤型態 × 三種趨勢環境 × 兩種下一收盤條件 × 四種出場，共168組。以下一實際收盤觀測模擬進場，後續收盤觀測達條件才退出；非盤中委託。每筆假設成本0.70%含摩擦、年化借券6%、額外股息拖累3%，壓力增加0.20%；不是實際歷史費率，非含息指數。無槓桿、不重疊持倉，逐筆等權。訓練至1974、驗證1975–1999、測試2000–末期。
資料來源：
- Samuel H. Williamson, MeasuringWorth「Daily Closing Values of the Dow Jones Average」，https://measuringworth.com/datasets/DJA/index.php
- 1896–2025 歷史鏡像：https://github.com/yauheniyadrozd/DJIA-Time-Series-Analysis-1896-2025 （CSV）
- 原站匯出2015-12-24–2025-12-24：https://measuringworth.com/datasets/DJA/export.php?monthStartD=12&dayStartD=24&yearStartD=2015&monthEndD=12&dayEndD=24&yearEndD=2025
- FRED / S&P Dow Jones Indices LLC 2025–2026 道瓊收盤：https://fred.stlouisfed.org/series/DJIA 。原始指數數據有權利限制，因此網站只發布自行計算的聚合績效，不再散布原始數列。
先將歷史鏡像以 dow-long.csv 存在 prepare_century.py 所在目錄，另下載兩份來源檔；FRED 檔名需以 fred- 開頭。執行 `python bear/prepare_century.py 2026-12-24 [前述原站匯出CSV] [fred-2025-2026.csv]` 合併並驗證重疊值；再 `python bear/century.py bear/dow-verified.csv 2026-12-24`。使用外部暫存資料測試時建議把這兩個腳本複製到暫存目錄執行，不將原始價格檔提交 Git。詳細來源哈希、重疊筆數、完整168組統計見 century.json。
 
康波比較：1929-10-01假設為冬季起點，分45/50/55年三種固定週期，每週期切四段冬/春/夏/秋；不是經濟史已確認的週期起訖。單獨比較日期式假說，不據此選策略或判定當前市場季節。參考 Jason Hecht (2025), doi:10.1080/09538259.2023.2280803。歷史策略為事後對照且百年約兩輪長期波動，樣本不足以證明週期具有預測力。

另按假設45/50/55年週期各四季，對168個模型逐一重新跑入場過濾及獨立持倉模擬，共2,016組，並檢驗相同策略及相同季節是否在三種週期長度都通過完整門檻。完整聚合結果為 century-phase-grid.csv。這些是事後日曆敏感度，不等同已驗證的經濟階段認定。
