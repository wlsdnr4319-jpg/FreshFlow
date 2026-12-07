// 받은 파일(Blob)을 브라우저 다운로드로 저장한다
export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

// 엑셀에서 바로 열리게: BOM + 쉼표 구분, 값에 쉼표·따옴표가 있으면 따옴표로 감싼다
const csvCell = (v) => (/[",\n]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v))
const toCsv = (rows) => '﻿' + rows.map((r) => r.map(csvCell).join(',')).join('\r\n')

// 표(2차원 배열)를 CSV 파일로 저장
export const saveCsv = (rows, filename) => saveBlob(new Blob([toCsv(rows)], { type: 'text/csv;charset=utf-8' }), filename)
