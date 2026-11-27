WITH joined_data AS (
    SELECT 
        l.period_date,
        r.policy_rate,
        l.total_loan,
        l.consumer_loan,
        l.housing_loan,
        l.auto_loan,
        l.other_consumer_loan
    FROM fact_consumer_loans l
    LEFT JOIN dim_policy_rate r 
        ON l.period_date = r.period_date
)
SELECT 
    period_date,
    policy_rate,
    total_loan,
    consumer_loan,
    housing_loan,
    auto_loan,
    other_consumer_loan,
    ROUND(((total_loan - LAG(total_loan, 12) OVER (ORDER BY period_date)) 
           / LAG(total_loan, 12) OVER (ORDER BY period_date)) * 100, 2) AS total_loan_yoy_pct,
    ROUND(((consumer_loan - LAG(consumer_loan, 12) OVER (ORDER BY period_date)) 
           / LAG(consumer_loan, 12) OVER (ORDER BY period_date)) * 100, 2) AS consumer_loan_yoy_pct,
    ROUND(((housing_loan - LAG(housing_loan, 12) OVER (ORDER BY period_date)) 
           / LAG(housing_loan, 12) OVER (ORDER BY period_date)) * 100, 2) AS housing_loan_yoy_pct,
    ROUND(((auto_loan - LAG(auto_loan, 12) OVER (ORDER BY period_date)) 
           / LAG(auto_loan, 12) OVER (ORDER BY period_date)) * 100, 2) AS auto_loan_yoy_pct,
    ROUND(((consumer_loan - LAG(consumer_loan, 1) OVER (ORDER BY period_date)) 
           / LAG(consumer_loan, 1) OVER (ORDER BY period_date)) * 100, 2) AS consumer_loan_mom_pct,
    ROUND((consumer_loan / total_loan) * 100, 2) AS consumer_to_total_share_pct,
    ROUND((housing_loan / consumer_loan) * 100, 2) AS housing_share_pct,
    ROUND((auto_loan / consumer_loan) * 100, 2) AS auto_share_pct
FROM joined_data
ORDER BY period_date;