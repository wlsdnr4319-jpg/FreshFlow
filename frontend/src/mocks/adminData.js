import { keyOf } from '../utils/format'

// 가짜 데이터. 품종 코드·이름은 data/품종_소비기한.csv, 로트는 API 27번 모양 (기준 날짜 2026-10-30)
export const products = [
  { item_code: '253', kind_code: '00', item_name: '깻잎', kind_name: '깻잎', category: '채소', shelf_days: 6 },
  { item_code: '245', kind_code: '00', item_name: '양파', kind_name: '양파', category: '채소',shelf_days: 21 },
  { item_code: '211', kind_code: '06', item_name: '배추', kind_name: '월동', category: '채소', shelf_days: 21 },
  { item_code: '252', kind_code: '00', item_name: '미나리', kind_name: '미나리', category: '나물', shelf_days:14 },
  { item_code: '226', kind_code: '00', item_name: '딸기', kind_name: '딸기', category: '과일', shelf_days: 5 },
  { item_code: '411', kind_code: '05', item_name: '사과', kind_name: '후지', category: '과일', shelf_days:21 },
  { item_code: '317', kind_code: '00', item_name: '새송이버섯', kind_name: '새송이버섯', category: '버섯', shelf_days: 4 },
  { item_code: '151', kind_code: '00', item_name: '고구마', kind_name: '밤', category: '서류', shelf_days: 21 },
  { item_code: '152', kind_code: '01', item_name: '감자', kind_name: '수미(노지)', category: '서류', shelf_days: 21 },
]

export const lots = [
  { lot_id: 'LOT-20261023-000001', item_code: '253', kind_code: '00', auction_date: '2026-10-23', expire_date: '2026-10-29', in_qty: 60, in_price: 6500, current_qty: 0, discarded_qty: 10, discarded_date: '2026-10-30'},
  { lot_id: 'LOT-20261026-000003', item_code: '253', kind_code: '00', auction_date: '2026-10-26', expire_date: '2026-11-01', in_qty: 60, in_price: 6800, current_qty: 25 },
  { lot_id: 'LOT-20261028-000002', item_code: '253', kind_code: '00', auction_date: '2026-10-28', expire_date: '2026-11-03', in_qty: 80, in_price: 7100, current_qty: 80 },
  { lot_id: 'LOT-20261030-000004', item_code: '253', kind_code: '00', auction_date: '2026-10-30', expire_date: '2026-11-05', in_qty: 50, in_price: 6900, current_qty: 50 },
  { lot_id: 'LOT-20261020-000001', item_code: '245', kind_code: '00', auction_date: '2026-10-20', expire_date: '2026-11-10', in_qty: 1500, in_price: 980, current_qty: 640 },
  { lot_id: 'LOT-20261029-000001', item_code: '252', kind_code: '00', auction_date: '2026-10-29', expire_date: '2026-11-12', in_qty: 70, in_price: 4500, current_qty: 70 },
  { lot_id: 'LOT-20261022-000002', item_code: '411', kind_code: '05', auction_date: '2026-10-22', expire_date: '2026-11-12', in_qty: 400, in_price: 4100, current_qty: 310 },
  { lot_id: 'LOT-20261027-000001', item_code: '317', kind_code: '00', auction_date: '2026-10-27', expire_date: '2026-10-31', in_qty: 120, in_price: 3300, current_qty: 45 },
  { lot_id: 'LOT-20261030-000001', item_code: '151', kind_code: '00', auction_date: '2026-10-30', expire_date: '2026-11-20', in_qty: 900, in_price: 3000, current_qty: 780 },
  { lot_id: 'LOT-20261025-000002', item_code: '152', kind_code: '01', auction_date: '2026-10-25', expire_date: '2026-11-15', in_qty: 1300, in_price: 1800, current_qty: 1100 },
  { lot_id: 'LOT-20261030-000002', item_code: '152', kind_code: '01', auction_date: '2026-10-30', expire_date: '2026-11-20', in_qty: 1300, in_price: 1800, current_qty: 1300 },
]

// API 22·23 모양의 주문 (가짜). 접수 주문의 수량이 곧 '출고 전 주문' (재고·예측·알림이 여기서 센다)
// 금액·품종 이름은 api 에서 붙인다. 딸기는 재고가 없어 ORD-20261030-0001 은 출고할 수 없다
export const orders = [
  { order_id: 'ORD-20261030-0001', client_id: 'CL-001', client_name: '싱싱마트', order_date: '2026-10-30', status: '접수', shipped_date: null,
    lines: [
      { line_no: 1, item_code: '253', kind_code: '00', qty: 40, unit_price: 8600 },
      { line_no: 2, item_code: '226', kind_code: '00', qty: 30, unit_price: 15900 },
    ] },
  { order_id: 'ORD-20261029-0002', client_id: 'CL-002', client_name: '한빛식자재', order_date: '2026-10-29', status: '접수', shipped_date: null,
    lines: [
      { line_no: 1, item_code: '151', kind_code: '00', qty: 120, unit_price: 3900 },
      { line_no: 2, item_code: '152', kind_code: '01', qty: 80, unit_price: 2350 },
    ] },
  { order_id: 'ORD-20261029-0001', client_id: 'CL-001', client_name: '싱싱마트', order_date: '2026-10-29', status: '출고', shipped_date: '2026-10-29',
    lines: [{ line_no: 1, item_code: '411', kind_code: '05', qty: 90, unit_price: 5200 }] },
  { order_id: 'ORD-20261028-0001', client_id: 'CL-002', client_name: '한빛식자재', order_date: '2026-10-28', status: '취소', shipped_date: null,
    lines: [{ line_no: 1, item_code: '245', kind_code: '00', qty: 200, unit_price: 1250 }] },
]

// API 9번 거래처 (가짜). 담당자·연락처·주소는 화면설계서 SCR-09 예시. 비밀번호는 저장하지 않는다
// 그린푸드는 10-27 에 첫 주문이라 기록 3일 (예측 불가 알림과 같은 값)
export const clients = [
  { client_id: 'CL-001', name: '싱싱마트', manager: '김담당', phone: '010-0000-0001', address: '서울시 송파구', login_id: 'client_a', margin_adj: 0.03, active: 1, created_date: '2023-11-01', first_order_date: '2023-11-06' },
  { client_id: 'CL-002', name: '한빛식자재', manager: '이담당', phone: '010-0000-0002', address: '경기도 성남시', login_id: 'client_b', margin_adj: -0.02, active: 1, created_date: '2023-11-02', first_order_date: '2023-11-06' },
  { client_id: 'CL-003', name: '그린푸드', manager: '박담당', phone: '010-0000-0003', address: '경기도 고양시', login_id: 'client_c', margin_adj: 0, active: 1, created_date: '2026-10-27', first_order_date: '2026-10-27' },
]

// API 40번 요약 카드 (화면설계서 SCR-04 예시 값). expiring_lots 는 api 에서 로트로 센다
export const dashboardSummary = {
  yesterday_sales: 3482000,
  yesterday_ship_count: 18,
  month_discard_loss: 412300,
  month_discard_lots: 23,
  pending_orders: 12,
  short_orders: 1,
}

// API 35번 중 로트로 계산할 수 없는 알림 (계약·거래처 가짜 데이터가 아직 없어서 고정)
export const fixedAlerts = [
  { type: 'price', contract_id: 'CT-20261019-CL001', client_name: '싱싱마트', item_code: '242', kind_code: '00', item_name: '풋고추', kind_name: '풋고추(녹광 등)', valid_from: '2026-10-19', unit_price: 6280, recent3_price: 5900, margin_now: 0.0644 },
  { type: 'contract', contract_id: 'CT-20261102-CL001', client_name: '싱싱마트', start_date: '2026-11-02' },
  { type: 'contract', contract_id: 'CT-20261102-CL002', client_name: '한빛식자재', start_date: '2026-11-02' },
  { type: 'contract', contract_id: 'CT-20261102-CL003', client_name: '그린푸드', start_date: '2026-11-02' },
  { type: 'forecast', client_id: 'CL-003', client_name: '그린푸드', record_days: 3 },
]

// API 40번 sales 모양의 주별 판매 (가짜). 08-03(월)부터 10-26(월)까지 13주, 분류마다 주 매출 기준값에서 ±20% 흔든다
// 기준값 합은 주 2,390만 원 ≈ 요약 카드 '어제 매출' 348만 원 × 주 6~7일
const CATEGORY_WEEK = { 채소: [8800000, 1800], 나물: [2200000, 5000], 과일: [7000000, 4500], 버섯: [1500000, 3500], 서류: [4400000, 2500] } // [주 매출 기준(원), 원/kg]
export const weeklySales = Array.from({ length: 13 }, (_, i) => {
  const monday = new Date(Date.UTC(2026, 7, 3 + i * 7)).toISOString().slice(0, 10)
  return Object.entries(CATEGORY_WEEK).map(([key, [base, price]], k) => {
    const amount = Math.round((base * (1 + 0.2 * Math.sin(i / 2 + k))) / 1000) * 1000
    return { period: monday, key, sold_qty: Math.round(amount / price), sales_amount: amount }
  })
}).flat()

// 거래처마다 분류별 몫 (가짜). 분류마다 두 거래처 합이 1 이라 거래처별 합 = 분류별 합 (API 40)
// 그린푸드는 10-27 에 등록해 출고가 없어서 뺀다 (출고 없는 거래처는 API 응답에 안 나옴)
export const clientShares = [
  { client_id: 'CL-001', name: '싱싱마트', share: { 채소: 0.45, 나물: 0.7, 과일: 0.6, 버섯: 0.35, 서류: 0.55 } },
  { client_id: 'CL-002', name: '한빛식자재', share: { 채소: 0.55, 나물: 0.3, 과일: 0.4, 버섯: 0.65, 서류: 0.45 } },
]

// API 37·38 예측 (가짜). 머신러닝 담당이 매일 넣는 sales_forecast·price_forecast 모양, 기준 날짜 2026-10-30
// 품종별 하루 판매량 기준(kg, 두 거래처 합). 거래처 몫은 clientShares, 날마다 ±15% 흔든다
// 그린푸드(CL-003)는 주문 기록이 28일보다 짧아 예측이 없다 (fixedAlerts 의 forecast 알림)
const DAILY_QTY = { '253-00': 35, '245-00': 220, '211-06': 300, '252-00': 30, '226-00': 45, '411-05': 120, '317-00': 40, '151-00': 260, '152-01': 330 }
export const salesForecast = clientShares.flatMap((c) =>
  products.flatMap((p) =>
    Array.from({ length: 7 }, (_, d) => ({
      client_id: c.client_id,
      item_code: p.item_code,
      kind_code: p.kind_code,
      target_date: new Date(Date.UTC(2026, 9, 31 + d)).toISOString().slice(0, 10), // 10-31 ~ 11-06
      pred_qty: Math.round(DAILY_QTY[keyOf(p)] * c.share[p.category] * (1 + 0.15 * Math.sin(d + 1)) * 10) / 10,
    })),
  ),
)

// 품종별 오늘 경락가와 2주차(11-07~11-13) 평균 경락가 예측 (원/kg)
// use_model 0 = 검증에서 '오늘 가격 그대로'보다 못한 품종, volatile 1 = 변동 큼 (REQ-11·42)
export const priceForecast = [
  { item_code: '253', kind_code: '00', today_price: 6900, pred_price: 7400, use_model: 1, volatile: 1 },
  { item_code: '245', kind_code: '00', today_price: 1000, pred_price: 960, use_model: 1, volatile: 0 },
  { item_code: '211', kind_code: '06', today_price: 820, pred_price: 910, use_model: 1, volatile: 0 },
  { item_code: '252', kind_code: '00', today_price: 4600, pred_price: 4450, use_model: 1, volatile: 0 },
  { item_code: '226', kind_code: '00', today_price: 12800, pred_price: 14100, use_model: 0, volatile: 1 },
  { item_code: '411', kind_code: '05', today_price: 4200, pred_price: 4150, use_model: 1, volatile: 0 },
  { item_code: '317', kind_code: '00', today_price: 3300, pred_price: 3380, use_model: 1, volatile: 0 },
  { item_code: '151', kind_code: '00', today_price: 3000, pred_price: 3100, use_model: 1, volatile: 0 },
  { item_code: '152', kind_code: '01', today_price: 1800, pred_price: 1860, use_model: 1, volatile: 0 },
]

// API 16·17 계약 (가짜). 지금 기간(10-19~11-01) 확정, 다음 기간(11-02~11-15) 초안 (시작 3일 전에 자동 생성)
// 그린푸드는 등록일(10-27)부터 지금 기간 끝까지 계약
export const contracts = [
  { contract_id: 'CT-20261019-CL001', client_id: 'CL-001', start_date: '2026-10-19', end_date: '2026-11-01', status: '확정', confirmed_by: 'AD-001', confirmed_at: '2026-10-16 09:12:00' },
  { contract_id: 'CT-20261019-CL002', client_id: 'CL-002', start_date: '2026-10-19', end_date: '2026-11-01', status: '확정', confirmed_by: 'AD-001', confirmed_at: '2026-10-16 09:15:00' },
  { contract_id: 'CT-20261027-CL003', client_id: 'CL-003', start_date: '2026-10-27', end_date: '2026-11-01', status: '확정', confirmed_by: 'AD-001', confirmed_at: '2026-10-27 10:02:00' },
  { contract_id: 'CT-20261102-CL001', client_id: 'CL-001', start_date: '2026-11-02', end_date: '2026-11-15', status: '초안', confirmed_by: null, confirmed_at: null },
  { contract_id: 'CT-20261102-CL002', client_id: 'CL-002', start_date: '2026-11-02', end_date: '2026-11-15', status: '초안', confirmed_by: null, confirmed_at: null },
  { contract_id: 'CT-20261102-CL003', client_id: 'CL-003', start_date: '2026-11-02', end_date: '2026-11-15', status: '초안', confirmed_by: null, confirmed_at: null },
]

// 처음 계약에 넣은 품종. 사과(후지)는 10-28 출하 시작이라 아직 어느 계약에도 없다 (43번 추가 후보로 보인다)
export const contractItemKeys = ['253-00', '245-00', '211-06', '252-00', '226-00', '317-00', '151-00', '152-01']

// 품종별 위험 완충분 b (모델 학습 때 계산해 저장, REQ-11·40). 변동 큼 품종은 상한 30%
export const bufferRates = { '253-00': 0.3, '245-00': 0.06, '211-06': 0.12, '252-00': 0.09, '226-00': 0.3, '411-05': 0.08, '317-00': 0.07, '151-00': 0.05, '152-01': 0.08 }

// 계약 뒤에 바꾼 줄 (API 20 기록). 적지 않은 칸은 직전 줄에서 복사한다
export const contractChanges = [
  { contract_id: 'CT-20261019-CL001', item_code: '253', kind_code: '00', valid_from: '2026-10-27', unit_price: 11200, is_active: 1, reason: '시세 상승 반영', changed_by: 'AD-001' },
  { contract_id: 'CT-20261019-CL001', item_code: '226', kind_code: '00', valid_from: '2026-10-29', is_active: 0, reason: '출하 종료', changed_by: 'AD-001' },
]