import os
import re
import sqlite3
import numpy as np
import pandas as pd

os.makedirs("data/processed", exist_ok=True)

THAI_MONTHS = {
    'ม.ค.': '01', 'ก.พ.': '02', 'มี.ค.': '03', 'เม.ย.': '04',
    'พ.ค.': '05', 'มิ.ย.': '06', 'ก.ค.': '07', 'ส.ค.': '08',
    'ก.ย.': '09', 'ต.ค.': '10', 'พ.ย.': '11', 'ธ.ค.': '12'
}

def parse_thai_month_header(text):
    text = str(text).strip()
    match = re.search(r'(ม\.ค\.|ก\.พ\.|มี\.ค\.|เม\.ย\.|พ\.ค\.|มิ\.ย\.|ก\.ค\.|ส\.ค\.|ก\.ย\.|ต\.ค\.|พ\.ย\.|ธ\.ค\.)\s*(\d{2,4})', text)
    if not match:
        return None
    m_str, y_str = match.group(1), match.group(2)
    year = int(y_str)
    if year < 100:
        year += 2500
    if year > 2400:
        year -= 543
    return f"{year}-{THAI_MONTHS[m_str]}-01"

def read_bot_horizontal_table(filepath, target_mapping):
    raw = pd.read_excel(filepath, header=None)
    header_row_idx = None
    for idx, row in raw.iterrows():
        row_str = " ".join(row.dropna().astype(str))
        if any(m in row_str for m in ['ม.ค.', 'ก.ค.', 'ส.ค.', 'ธ.ค.']):
            header_row_idx = idx
            break
    if header_row_idx is None:
        raise ValueError(f"ไม่พบแถวหัวตารางเดือนในไฟล์ {filepath}")

    date_cols = {}
    for col_idx in range(raw.shape[1]):
        parsed_date = parse_thai_month_header(raw.iloc[header_row_idx, col_idx])
        if parsed_date:
            date_cols[col_idx] = parsed_date

    extracted = {d: {} for d in date_cols.values()}
    for row_idx in range(header_row_idx + 1, raw.shape[0]):
        col_a = str(raw.iloc[row_idx, 0]) if pd.notna(raw.iloc[row_idx, 0]) else ""
        col_b = str(raw.iloc[row_idx, 1]) if raw.shape[1] > 1 and pd.notna(raw.iloc[row_idx, 1]) else ""
        full_label = f"{col_a} {col_b}".strip()
        clean_label = re.sub(r'^[\d\.\-\s]+', '', full_label).strip()

        for key_col, keywords in target_mapping.items():
            if any(clean_label.startswith(kw) for kw in keywords):
                for col_idx, d_str in date_cols.items():
                    if key_col not in extracted[d_str]:
                        val = str(raw.iloc[row_idx, col_idx]).replace(',', '').strip()
                        try:
                            extracted[d_str][key_col] = float(val)
                        except ValueError:
                            extracted[d_str][key_col] = np.nan

    df = pd.DataFrame.from_dict(extracted, orient='index').reset_index()
    df.rename(columns={'index': 'period_date'}, inplace=True)
    return df

def audit_data_quality(df, table_name, raw_count_before_dedup):
    audit_rows = []
    total_rows = len(df)
    dup_removed = raw_count_before_dedup - total_rows
    for col in df.columns:
        if col == 'period_date':
            continue
        null_cnt = int(df[col].isna().sum())
        completeness = round(((total_rows - null_cnt) / total_rows) * 100, 2) if total_rows > 0 else 0
        s = df[col].dropna()
        z = np.abs((s - s.mean()) / s.std()) if len(s) > 1 and s.std() != 0 else pd.Series([0])
        outliers = int((z > 3).sum())
        audit_rows.append({
            'table_name': table_name,
            'column_name': col,
            'clean_records': total_rows,
            'duplicates_resolved': dup_removed,
            'missing_values': null_cnt,
            'completeness_pct': completeness,
            'outliers_z3': outliers,
            'start_date': df['period_date'].min(),
            'end_date': df['period_date'].max()
        })
    return pd.DataFrame(audit_rows)

if __name__ == "__main__":
    loan_targets = {
        'total_loan': ['ยอดคงค้างเงินให้กู้ยืมทั้งสิ้น'],
        'consumer_loan': ['การอุปโภคบริโภคส่วนบุคคล'],
        'housing_loan': ['การจัดหาที่อยู่อาศัย'],
        'auto_loan': ['การซื้อหรือเช่าซื้อรถยนต์และรถจักรยานยนต์'],
        'other_consumer_loan': ['การบริโภคส่วนบุคคลอื่นๆ']
    }
    rate_targets = {
        'policy_rate': ['อัตราดอกเบี้ยนโยบาย']
    }

    df_l4 = read_bot_horizontal_table("data/raw/loans_s4.xlsx", loan_targets)
    df_l5 = read_bot_horizontal_table("data/raw/loans_s5.xlsx", loan_targets)
    loans_raw = pd.concat([df_l4, df_l5], ignore_index=True)
    loans_clean = loans_raw.sort_values('period_date').drop_duplicates(subset=['period_date'], keep='last').reset_index(drop=True)

    df_r2 = read_bot_horizontal_table("data/raw/rate_s2.xlsx", rate_targets)
    df_r4 = read_bot_horizontal_table("data/raw/rate_s4.xlsx", rate_targets)
    rate_raw = pd.concat([df_r2, df_r4], ignore_index=True)
    rate_clean = rate_raw.sort_values('period_date').drop_duplicates(subset=['period_date'], keep='last').reset_index(drop=True)

    dq_loans = audit_data_quality(loans_clean, "fact_consumer_loans", len(loans_raw))
    dq_rate = audit_data_quality(rate_clean, "dim_policy_rate", len(rate_raw))
    dq_report = pd.concat([dq_loans, dq_rate], ignore_index=True)

    conn = sqlite3.connect("data/processed/bot_analytics.db")
    loans_clean.to_sql("fact_consumer_loans", conn, if_exists="replace", index=False)
    rate_clean.to_sql("dim_policy_rate", conn, if_exists="replace", index=False)
    dq_report.to_sql("dq_audit_log", conn, if_exists="replace", index=False)

    with open("analysis.sql", "r", encoding="utf-8") as f:
        sql_query = f.read()
    summary_df = pd.read_sql_query(sql_query, conn)
    conn.close()

    summary_df.to_csv("data/processed/analytics_summary.csv", index=False)
    dq_report.to_csv("data/processed/dq_report.csv", index=False)

    print("\n=== รันสำเร็จ! สรุปผลตรวจสอบคุณภาพข้อมูล (Data Quality Audit) ===")
    print(dq_report[['table_name', 'column_name', 'clean_records', 'completeness_pct', 'start_date', 'end_date']].to_string(index=False))
    print("\n=== ตัวอย่างข้อมูลวิเคราะห์ 5 เดือนล่าสุด ===")
    print(summary_df[['period_date', 'policy_rate', 'consumer_loan', 'consumer_loan_yoy_pct', 'auto_loan_yoy_pct']].tail(5).to_string(index=False))