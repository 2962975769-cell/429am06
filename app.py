import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from database import DatabaseManager
from data_collector import DataCollector
from analyzer import HealthAnalyzer
from report_generator import WeeklyReportGenerator
from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, WeightRecord
)

st.set_page_config(
    page_title="个人健康数据仪表盘",
    page_icon="❤️",
    layout="wide",
    initial_sidebar_state="expanded"
)


@st.cache_resource
def init_services():
    db = DatabaseManager()
    collector = DataCollector(db)
    analyzer = HealthAnalyzer(db)
    reporter = WeeklyReportGenerator(db)
    return db, collector, analyzer, reporter


db, collector, analyzer, reporter = init_services()


def main():
    st.title("❤️ 个人健康数据仪表盘")
    st.markdown("---")
    
    page = st.sidebar.selectbox(
        "导航",
        ["数据概览", "趋势分析", "关联分析", "健康周报", "数据管理", "导入数据"]
    )
    
    if page == "数据概览":
        show_overview()
    elif page == "趋势分析":
        show_trends()
    elif page == "关联分析":
        show_correlations()
    elif page == "健康周报":
        show_weekly_report()
    elif page == "数据管理":
        show_data_management()
    elif page == "导入数据":
        show_data_import()


def show_overview():
    st.header("📊 数据概览")
    
    col1, col2 = st.columns(2)
    with col1:
        end_date = st.date_input("结束日期", date.today())
    with col2:
        days = st.selectbox("时间范围", [7, 14, 30, 60, 90], index=2)
    
    start_date = end_date - timedelta(days=days - 1)
    
    df = analyzer.get_combined_metrics(start_date, end_date)
    
    if df.empty:
        st.warning("暂无数据，请先导入或添加数据")
        st.info("前往「导入数据」页面可以生成示例数据")
        return
    
    st.subheader("关键指标")
    
    metric_cols = st.columns(4)
    
    sleep_stats = analyzer.get_metric_statistics("sleep_total_minutes", start_date, end_date)
    with metric_cols[0]:
        avg_sleep_hours = sleep_stats.get("mean", 0) / 60 if sleep_stats else 0
        st.metric(
            "平均睡眠时长",
            f"{avg_sleep_hours:.1f} 小时",
            delta=None
        )
    
    activity_stats = analyzer.get_metric_statistics("activity_steps", start_date, end_date)
    with metric_cols[1]:
        avg_steps = activity_stats.get("mean", 0) if activity_stats else 0
        st.metric(
            "平均每日步数",
            f"{int(avg_steps)} 步",
            delta=None
        )
    
    hr_stats = analyzer.get_metric_statistics("hr_resting", start_date, end_date)
    with metric_cols[2]:
        avg_hr = hr_stats.get("mean", 0) if hr_stats else 0
        st.metric(
            "平均静息心率",
            f"{avg_hr:.1f} BPM",
            delta=None
        )
    
    weight_stats = analyzer.get_metric_statistics("weight_kg", start_date, end_date)
    with metric_cols[3]:
        avg_weight = weight_stats.get("mean", 0) if weight_stats else 0
        st.metric(
            "平均体重",
            f"{avg_weight:.1f} kg" if avg_weight > 0 else "暂无数据",
            delta=None
        )
    
    st.markdown("---")
    
    tab1, tab2, tab3, tab4 = st.tabs(["睡眠趋势", "活动趋势", "心率趋势", "体重趋势"])
    
    with tab1:
        if "sleep_total_minutes" in df.columns:
            fig = px.line(
                df, x="date", y="sleep_total_minutes",
                title="睡眠时长趋势",
                labels={"sleep_total_minutes": "睡眠时长 (分钟)", "date": "日期"}
            )
            fig.add_hline(y=420, line_dash="dash", line_color="green", 
                         annotation_text="推荐: 420分钟(7小时)")
            st.plotly_chart(fig, use_container_width=True)
            
            sleep_subset = df[["date", "sleep_deep_minutes", "sleep_rem_minutes"]].dropna()
            if not sleep_subset.empty:
                fig2 = go.Figure()
                fig2.add_trace(go.Bar(
                    x=sleep_subset["date"], y=sleep_subset["sleep_deep_minutes"],
                    name="深度睡眠"
                ))
                fig2.add_trace(go.Bar(
                    x=sleep_subset["date"], y=sleep_subset["sleep_rem_minutes"],
                    name="REM睡眠"
                ))
                fig2.update_layout(barmode="stack", title="睡眠构成分析")
                st.plotly_chart(fig2, use_container_width=True)
    
    with tab2:
        if "activity_steps" in df.columns:
            fig = px.bar(
                df, x="date", y="activity_steps",
                title="每日步数",
                labels={"activity_steps": "步数", "date": "日期"},
                color="activity_steps",
                color_continuous_scale="Viridis"
            )
            fig.add_hline(y=8000, line_dash="dash", line_color="green",
                         annotation_text="推荐: 8000步")
            st.plotly_chart(fig, use_container_width=True)
            
            if "activity_active_minutes" in df.columns:
                fig2 = px.line(
                    df, x="date", y="activity_active_minutes",
                    title="活动分钟数",
                    labels={"activity_active_minutes": "分钟", "date": "日期"}
                )
                st.plotly_chart(fig2, use_container_width=True)
    
    with tab3:
        if "hr_resting" in df.columns:
            fig = px.line(
                df, x="date", y="hr_resting",
                title="静息心率趋势",
                labels={"hr_resting": "心率 (BPM)", "date": "日期"}
            )
            fig.add_hline(y=70, line_dash="dash", line_color="orange",
                         annotation_text="警戒阈值: 70 BPM")
            fig.add_hline(y=85, line_dash="dash", line_color="red",
                         annotation_text="高值警告: 85 BPM")
            st.plotly_chart(fig, use_container_width=True)
            
            if "hr_variability" in df.columns:
                fig2 = px.line(
                    df, x="date", y="hr_variability",
                    title="心率变异性 (HRV)",
                    labels={"hr_variability": "HRV (ms)", "date": "日期"}
                )
                st.plotly_chart(fig2, use_container_width=True)
    
    with tab4:
        if "weight_kg" in df.columns and df["weight_kg"].notna().any():
            fig = px.scatter(
                df, x="date", y="weight_kg",
                title="体重变化趋势",
                labels={"weight_kg": "体重 (kg)", "date": "日期"},
                trendline="ols"
            )
            st.plotly_chart(fig, use_container_width=True)
            
            if "bmi" in df.columns and df["bmi"].notna().any():
                fig2 = px.line(
                    df, x="date", y="bmi",
                    title="BMI变化",
                    labels={"bmi": "BMI", "date": "日期"}
                )
                st.plotly_chart(fig2, use_container_width=True)


def show_trends():
    st.header("📈 趋势分析")
    
    col1, col2 = st.columns(2)
    with col1:
        end_date = st.date_input("结束日期", date.today(), key="trend_end")
    with col2:
        days = st.selectbox("分析周期", [7, 14, 30, 60, 90], index=2, key="trend_days")
    
    start_date = end_date - timedelta(days=days - 1)
    
    metrics = [
        ("sleep_total_minutes", "总睡眠时长 (分钟)"),
        ("sleep_efficiency", "睡眠效率 (%)"),
        ("activity_steps", "每日步数"),
        ("activity_active_minutes", "活动分钟数"),
        ("hr_resting", "静息心率 (BPM)"),
        ("hr_variability", "心率变异性 (ms)"),
        ("weight_kg", "体重 (kg)")
    ]
    
    selected_metric = st.selectbox(
        "选择指标进行分析",
        metrics,
        format_func=lambda x: x[1]
    )
    
    metric_code = selected_metric[0]
    metric_name = selected_metric[1]
    
    trend = analyzer.analyze_trend(metric_code, start_date, end_date)
    
    if trend.get("sample_size", 0) < 3:
        st.warning("数据点不足，无法进行趋势分析")
        return
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "趋势方向",
            trend["direction"],
            delta=f"{trend['change_percent']:.1f}%"
        )
    
    with col2:
        st.metric(
            "变化斜率",
            f"{trend['slope']:.4f}"
        )
    
    with col3:
        st.metric(
            "R² 值",
            f"{trend['r_squared']:.3f}"
        )
    
    with col4:
        st.metric(
            "P 值",
            f"{trend['p_value']:.4f}" if trend.get("p_value") else "N/A"
        )
    
    if trend.get("p_value") and trend["p_value"] < 0.05:
        st.success(f"该趋势在统计学上显著 (p < 0.05)")
    else:
        st.info("该趋势在统计学上不显著")
    
    st.markdown("---")
    st.subheader("详细趋势数据")
    
    df = analyzer.get_combined_metrics(start_date, end_date)
    if metric_code in df.columns:
        series = df[["date", metric_code]].dropna()
        
        fig = px.scatter(
            series, x="date", y=metric_code,
            title=f"{metric_name} 趋势",
            labels={metric_code: metric_name, "date": "日期"},
            trendline="ols",
            trendline_color_override="red"
        )
        st.plotly_chart(fig, use_container_width=True)
        
        stats = analyzer.get_metric_statistics(metric_code, start_date, end_date)
        if stats:
            st.subheader("统计摘要")
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("平均值", f"{stats['mean']:.2f}")
                st.metric("中位数", f"{stats['median']:.2f}")
            with col2:
                st.metric("最小值", f"{stats['min']:.2f}")
                st.metric("最大值", f"{stats['max']:.2f}")
            with col3:
                st.metric("标准差", f"{stats['std']:.2f}" if stats.get('std') else "N/A")
                st.metric("样本数", f"{stats['count']}")


def show_correlations():
    st.header("🔗 跨维度关联分析")
    
    col1, col2 = st.columns(2)
    with col1:
        end_date = st.date_input("结束日期", date.today(), key="corr_end")
    with col2:
        days = st.selectbox("分析周期", [14, 30, 60, 90], index=1, key="corr_days")
    
    start_date = end_date - timedelta(days=days - 1)
    
    analysis_type = st.radio(
        "分析类型",
        ["同期分析", "滞后1天分析", "全部"]
    )
    
    with st.expander("自定义指标分析"):
        metric_options = [
            ("sleep_total_minutes", "总睡眠时长"),
            ("sleep_deep_minutes", "深度睡眠"),
            ("sleep_efficiency", "睡眠效率"),
            ("activity_steps", "步数"),
            ("activity_active_minutes", "活动分钟数"),
            ("activity_calories", "消耗卡路里"),
            ("hr_resting", "静息心率"),
            ("hr_variability", "心率变异性"),
            ("weight_kg", "体重")
        ]
        
        col_a, col_b = st.columns(2)
        with col_a:
            metric1 = st.selectbox("指标 A", metric_options, format_func=lambda x: x[1], key="m1")
        with col_b:
            metric2 = st.selectbox("指标 B", metric_options, format_func=lambda x: x[1], key="m2")
        
        lag = st.number_input("滞后天数", min_value=0, max_value=7, value=0)
        
        if st.button("计算相关性"):
            result = analyzer.calculate_correlation(
                metric1[0], metric2[0], start_date, end_date, lag_days=int(lag)
            )
            
            st.subheader("相关性结果")
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("皮尔逊相关系数", f"{result.get('correlation', 'N/A')}")
            with col2:
                st.metric("斯皮尔曼相关系数", f"{result.get('spearman_correlation', 'N/A')}")
            with col3:
                st.metric("相关强度", result.get("strength", "N/A"))
            
            if result.get("significant"):
                st.success(f"统计显著 (p = {result.get('p_value'):.4f})")
            else:
                st.info(f"统计不显著 (p = {result.get('p_value', 'N/A')})")
            
            st.metric("样本数", f"{result.get('sample_size', 0)}")
    
    st.markdown("---")
    st.subheader("自动发现的关键关联")
    
    all_correlations = analyzer.calculate_all_correlations(
        start_date, end_date, include_lag_analysis=True
    )
    
    if not all_correlations:
        st.info("未发现显著的关联关系，可能需要更多数据")
        return
    
    metric_display_names = {
        "sleep_total_minutes": "总睡眠时长",
        "sleep_deep_minutes": "深度睡眠",
        "sleep_efficiency": "睡眠效率",
        "hr_resting": "静息心率",
        "hr_variability": "心率变异性",
        "activity_steps": "步数",
        "activity_active_minutes": "活动分钟数",
        "activity_calories": "消耗卡路里",
        "weight_kg": "体重"
    }
    
    filtered_correlations = []
    for corr in all_correlations:
        if analysis_type == "同期分析" and corr.get("analysis_type") != "同期":
            continue
        if analysis_type == "滞后1天分析" and corr.get("analysis_type") != "滞后1天":
            continue
        filtered_correlations.append(corr)
    
    if not filtered_correlations:
        st.info(f"当前筛选条件下没有数据")
    else:
        display_data = []
        for corr in filtered_correlations[:10]:
            display_data.append({
                "指标 A": metric_display_names.get(corr["metric1"], corr["metric1"]),
                "指标 B": metric_display_names.get(corr["metric2"], corr["metric2"]),
                "相关系数": corr.get("correlation", 0),
                "强度": corr.get("strength", ""),
                "分析类型": corr.get("analysis_type", ""),
                "显著": "是" if corr.get("significant") else "否"
            })
        
        st.dataframe(pd.DataFrame(display_data), use_container_width=True)
        
        st.subheader("可视化热力图")
        
        df = analyzer.get_combined_metrics(start_date, end_date)
        numeric_cols = [c for c in df.columns if c != "date" and df[c].dtype in ["float64", "int64"]]
        
        if len(numeric_cols) >= 3:
            corr_matrix = df[numeric_cols].corr()
            
            renamed_cols = {c: metric_display_names.get(c, c) for c in numeric_cols}
            corr_matrix = corr_matrix.rename(columns=renamed_cols, index=renamed_cols)
            
            fig = px.imshow(
                corr_matrix,
                title="指标相关性热力图",
                color_continuous_scale="RdBu_r",
                zmin=-1, zmax=1,
                text_auto=".2f"
            )
            st.plotly_chart(fig, use_container_width=True)


def show_weekly_report():
    st.header("📋 健康周报")
    
    tab1, tab2 = st.tabs(["生成新报告", "历史报告"])
    
    with tab1:
        col1, col2 = st.columns(2)
        with col1:
            ref_date = st.date_input("参考日期", date.today())
        
        start_date, end_date = reporter.get_week_dates(ref_date)
        
        st.info(f"报告周期: {start_date} 至 {end_date}")
        
        if st.button("生成健康周报", type="primary"):
            with st.spinner("正在分析数据并生成报告..."):
                report = reporter.generate_report(start_date, end_date)
                
                st.success("报告生成成功！")
                
                st.divider()
                
                st.subheader("📊 数据摘要")
                
                summary = report.summary
                
                col1, col2, col3, col4 = st.columns(4)
                
                sleep = summary.get("sleep", {})
                with col1:
                    st.metric(
                        "平均睡眠",
                        f"{sleep.get('avg_total_hours', 'N/A')} 小时"
                    )
                    st.metric(
                        "良好睡眠天数",
                        f"{sleep.get('good_sleep_days', 0)} 天"
                    )
                
                activity = summary.get("activity", {})
                with col2:
                    st.metric(
                        "平均步数",
                        f"{int(activity.get('avg_steps', 0)) if activity.get('avg_steps') else 'N/A'} 步"
                    )
                    st.metric(
                        "达标天数",
                        f"{activity.get('steps_goal_met_days', 0)} 天"
                    )
                
                hr = summary.get("heart_rate", {})
                with col3:
                    st.metric(
                        "平均静息心率",
                        f"{hr.get('avg_resting_hr', 'N/A')} BPM"
                    )
                    st.metric(
                        "理想心率天数",
                        f"{hr.get('optimal_resting_days', 0)} 天"
                    )
                
                weight = summary.get("weight", {})
                with col4:
                    st.metric(
                        "平均体重",
                        f"{weight.get('avg_weight', 'N/A')} kg"
                    )
                    if weight.get("change_kg"):
                        st.metric(
                            "本周变化",
                            f"{weight['change_kg']} kg",
                            delta=f"{weight['change_percent']}%"
                        )
                
                st.divider()
                
                st.subheader("🔗 关键关联发现")
                if report.correlations:
                    metric_names = {
                        "sleep_total_minutes": "总睡眠时长",
                        "sleep_deep_minutes": "深度睡眠",
                        "sleep_efficiency": "睡眠效率",
                        "hr_resting": "静息心率",
                        "hr_variability": "心率变异性",
                        "activity_steps": "步数",
                        "activity_active_minutes": "活动分钟数",
                        "weight_kg": "体重"
                    }
                    
                    for i, corr in enumerate(report.correlations[:3], 1):
                        m1 = metric_names.get(corr["metric1"], corr["metric1"])
                        m2 = metric_names.get(corr["metric2"], corr["metric2"])
                        corr_val = corr.get("correlation", 0)
                        rel_type = "正相关" if corr_val > 0 else "负相关"
                        
                        with st.expander(f"发现 {i}: {m1} - {m2}", expanded=True):
                            st.write(f"**相关系数**: {corr_val} ({rel_type})")
                            st.write(f"**分析类型**: {corr.get('analysis_type', '同期')}")
                            st.write(f"**统计显著性**: {'显著' if corr.get('significant') else '不显著'}")
                else:
                    st.info("本周未发现显著的关联关系")
                
                st.divider()
                
                st.subheader("💡 个性化建议")
                if report.recommendations:
                    for i, rec in enumerate(report.recommendations, 1):
                        priority_color = {
                            "高优先级": "red",
                            "中优先级": "orange",
                            "低优先级": "blue"
                        }.get(rec.get("priority", "低优先级"), "blue")
                        
                        with st.expander(
                            f"建议 {i} [{rec.get('priority')}] - {rec.get('category')}",
                            expanded=rec.get("priority") == "高优先级"
                        ):
                            st.markdown(f"**标题**: {rec.get('title')}")
                            st.markdown(f"**描述**: {rec.get('description')}")
                            
                            actions = rec.get("action_items", [])
                            if actions:
                                st.markdown("**行动建议**:")
                                for j, action in enumerate(actions, 1):
                                    st.markdown(f"{j}. {action}")
                else:
                    st.info("暂无建议")
                
                st.divider()
                
                report_text = reporter.get_report_as_text(report)
                st.download_button(
                    "下载报告 (文本格式)",
                    data=report_text,
                    file_name=f"health_report_{start_date.strftime('%Y%m%d')}.txt",
                    mime="text/plain"
                )
    
    with tab2:
        st.subheader("历史报告")
        
        reports = reporter.db_manager.get_weekly_reports(limit=10)
        
        if not reports:
            st.info("暂无历史报告，请先生成报告")
        else:
            for report in reports:
                with st.expander(f"报告: {report.start_date} - {report.end_date}"):
                    st.write(f"生成时间: {report.generated_at}")
                    st.write(f"报告ID: {report.report_id}")
                    
                    summary = report.summary
                    if "sleep" in summary:
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            st.metric("平均睡眠", f"{summary['sleep'].get('avg_total_hours', 'N/A')} 小时")
                        with col2:
                            st.metric("平均步数", f"{int(summary['activity'].get('avg_steps', 0)) if summary['activity'].get('avg_steps') else 'N/A'}")
                        with col3:
                            st.metric("静息心率", f"{summary['heart_rate'].get('avg_resting_hr', 'N/A')} BPM")


def show_data_management():
    st.header("🗂️ 数据管理")
    
    record_type = st.selectbox(
        "选择数据类型",
        ["睡眠记录", "活动记录", "心率记录", "体重记录"]
    )
    
    type_map = {
        "睡眠记录": "sleep",
        "活动记录": "activity",
        "心率记录": "heart_rate",
        "体重记录": "weight"
    }
    
    record_code = type_map[record_type]
    
    tab1, tab2 = st.tabs(["添加新记录", "查看/编辑现有数据"])
    
    with tab1:
        st.subheader(f"添加{record_type}")
        
        record_date = st.date_input("日期", date.today())
        
        if record_code == "sleep":
            col1, col2 = st.columns(2)
            with col1:
                bed_hour = st.time_input("上床时间", value=datetime.strptime("22:00", "%H:%M").time())
                total_minutes = st.number_input("总睡眠时长 (分钟)", min_value=0, max_value=720, value=420)
                deep_minutes = st.number_input("深度睡眠 (分钟)", min_value=0, max_value=total_minutes, value=90)
            with col2:
                wake_hour = st.time_input("起床时间", value=datetime.strptime("06:00", "%H:%M").time())
                rem_minutes = st.number_input("REM睡眠 (分钟)", min_value=0, max_value=total_minutes-deep_minutes, value=100)
                efficiency = st.slider("睡眠效率 (%)", min_value=0, max_value=100, value=85)
            
            if st.button("保存睡眠记录"):
                record = SleepRecord(
                    record_date=record_date,
                    bed_time=datetime.combine(record_date, bed_hour),
                    wake_time=datetime.combine(record_date + timedelta(days=1), wake_hour) 
                              if wake_hour.hour < bed_hour.hour else datetime.combine(record_date, wake_hour),
                    total_minutes=total_minutes,
                    deep_minutes=deep_minutes,
                    rem_minutes=rem_minutes,
                    light_minutes=total_minutes - deep_minutes - rem_minutes 
                                  if total_minutes > deep_minutes + rem_minutes else 0,
                    sleep_efficiency=efficiency,
                    source="manual"
                )
                db.save_sleep_record(record)
                st.success("睡眠记录保存成功！")
        
        elif record_code == "activity":
            col1, col2 = st.columns(2)
            with col1:
                steps = st.number_input("步数", min_value=0, max_value=50000, value=8000, step=100)
                active_minutes = st.number_input("活动分钟数", min_value=0, max_value=480, value=45)
                calories = st.number_input("消耗卡路里", min_value=0, max_value=5000, value=2200)
            with col2:
                distance = st.number_input("距离 (公里)", min_value=0.0, max_value=100.0, value=5.0, step=0.1)
                floors = st.number_input("爬楼层数", min_value=0, max_value=100, value=10)
                activity_type = st.selectbox(
                    "活动类型",
                    ["walking", "running", "cycling", "strength_training", "yoga", "其他"]
                )
            
            if st.button("保存活动记录"):
                record = ActivityRecord(
                    record_date=record_date,
                    steps=steps,
                    active_minutes=active_minutes,
                    calories_burned=calories,
                    distance_km=distance,
                    floors_climbed=floors,
                    activity_type=activity_type,
                    source="manual"
                )
                db.save_activity_record(record)
                st.success("活动记录保存成功！")
        
        elif record_code == "heart_rate":
            col1, col2 = st.columns(2)
            with col1:
                resting_hr = st.number_input("静息心率 (BPM)", min_value=30, max_value=150, value=65)
                avg_hr = st.number_input("平均心率 (BPM)", min_value=40, max_value=180, value=75)
            with col2:
                max_hr = st.number_input("最高心率 (BPM)", min_value=50, max_value=220, value=120)
                hrv = st.number_input("心率变异性 (ms)", min_value=0, max_value=100, value=45)
            
            if st.button("保存心率记录"):
                record = HeartRateRecord(
                    record_date=record_date,
                    resting_hr=resting_hr,
                    avg_hr=avg_hr,
                    max_hr=max_hr,
                    min_hr=resting_hr - 5 if resting_hr > 5 else None,
                    hr_variability=hrv,
                    source="manual"
                )
                db.save_heart_rate_record(record)
                st.success("心率记录保存成功！")
        
        elif record_code == "weight":
            col1, col2 = st.columns(2)
            with col1:
                weight_kg = st.number_input("体重 (kg)", min_value=30.0, max_value=200.0, value=70.0, step=0.1)
                body_fat = st.number_input("体脂率 (%)", min_value=5.0, max_value=60.0, value=22.0, step=0.1)
            with col2:
                height = st.number_input("身高 (米)", min_value=1.0, max_value=2.5, value=1.75, step=0.01)
                muscle_mass = st.number_input("肌肉量 (kg)", min_value=0.0, max_value=100.0, value=35.0, step=0.1)
            
            bmi = weight_kg / (height ** 2) if height > 0 else 0
            st.info(f"计算的 BMI: {bmi:.1f}")
            
            if st.button("保存体重记录"):
                record = WeightRecord(
                    record_date=record_date,
                    weight_kg=weight_kg,
                    body_fat_percent=body_fat,
                    bmi=round(bmi, 1),
                    muscle_mass_kg=muscle_mass,
                    source="manual"
                )
                db.save_weight_record(record)
                st.success("体重记录保存成功！")
    
    with tab2:
        st.subheader(f"查看{record_type}数据")
        
        col1, col2 = st.columns(2)
        with col1:
            view_start = st.date_input("开始日期", date.today() - timedelta(days=30))
        with col2:
            view_end = st.date_input("结束日期", date.today())
        
        if record_code == "sleep":
            records = db.get_sleep_records(view_start, view_end)
            if records:
                data = []
                for r in records:
                    data.append({
                        "日期": r.record_date,
                        "总睡眠(分钟)": r.total_minutes,
                        "深度睡眠(分钟)": r.deep_minutes,
                        "REM(分钟)": r.rem_minutes,
                        "效率(%)": r.sleep_efficiency,
                        "来源": r.source
                    })
                st.dataframe(pd.DataFrame(data), use_container_width=True)
            else:
                st.info("暂无数据")
        
        elif record_code == "activity":
            records = db.get_activity_records(view_start, view_end)
            if records:
                data = []
                for r in records:
                    data.append({
                        "日期": r.record_date,
                        "步数": r.steps,
                        "活动分钟": r.active_minutes,
                        "卡路里": r.calories_burned,
                        "距离(km)": r.distance_km,
                        "来源": r.source
                    })
                st.dataframe(pd.DataFrame(data), use_container_width=True)
            else:
                st.info("暂无数据")
        
        elif record_code == "heart_rate":
            records = db.get_heart_rate_records(view_start, view_end)
            if records:
                data = []
                for r in records:
                    data.append({
                        "日期": r.record_date,
                        "静息心率": r.resting_hr,
                        "平均心率": r.avg_hr,
                        "最高心率": r.max_hr,
                        "HRV": r.hr_variability,
                        "来源": r.source
                    })
                st.dataframe(pd.DataFrame(data), use_container_width=True)
            else:
                st.info("暂无数据")
        
        elif record_code == "weight":
            records = db.get_weight_records(view_start, view_end)
            if records:
                data = []
                for r in records:
                    data.append({
                        "日期": r.record_date,
                        "体重(kg)": r.weight_kg,
                        "体脂率(%)": r.body_fat_percent,
                        "BMI": r.bmi,
                        "肌肉量(kg)": r.muscle_mass_kg,
                        "来源": r.source
                    })
                st.dataframe(pd.DataFrame(data), use_container_width=True)
            else:
                st.info("暂无数据")


def show_data_import():
    st.header("📥 数据导入")
    
    st.markdown("""
    此页面允许您从不同来源导入健康数据。目前支持:
    - **模拟数据生成**: 用于测试和演示
    - **手动批量输入**: 通过表单批量添加数据
    """)
    
    tab1, tab2, tab3 = st.tabs(["生成模拟数据", "模拟Apple Health", "模拟Google Fit"])
    
    with tab1:
        st.subheader("生成测试数据")
        
        days = st.slider("生成天数", min_value=7, max_value=90, value=30)
        
        if st.button("生成模拟数据", type="primary"):
            with st.spinner(f"正在生成 {days} 天的健康数据..."):
                collector.load_sample_data(days=days)
                st.success(f"成功生成 {days} 天的健康数据！")
                
                st.info("数据已保存到本地数据库，您可以在「数据概览」页面查看")
    
    with tab2:
        st.subheader("模拟 Apple Health 数据")
        
        col1, col2 = st.columns(2)
        with col1:
            ah_start = st.date_input("开始日期", date.today() - timedelta(days=14), key="ah_start")
        with col2:
            ah_end = st.date_input("结束日期", date.today(), key="ah_end")
        
        if st.button("从 Apple Health 导入"):
            with st.spinner("正在从 Apple Health 导入数据..."):
                data = collector.import_from_source(
                    "apple_health",
                    start_date=ah_start,
                    end_date=ah_end,
                    save_to_db=True
                )
                
                st.success("导入成功！")
                
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("睡眠记录", len(data.get("sleep", [])))
                with col2:
                    st.metric("活动记录", len(data.get("activity", [])))
                with col3:
                    st.metric("心率记录", len(data.get("heart_rate", [])))
                with col4:
                    st.metric("体重记录", len(data.get("weight", [])))
    
    with tab3:
        st.subheader("模拟 Google Fit 数据")
        
        col1, col2 = st.columns(2)
        with col1:
            gf_start = st.date_input("开始日期", date.today() - timedelta(days=14), key="gf_start")
        with col2:
            gf_end = st.date_input("结束日期", date.today(), key="gf_end")
        
        if st.button("从 Google Fit 导入"):
            with st.spinner("正在从 Google Fit 导入数据..."):
                data = collector.import_from_source(
                    "google_fit",
                    start_date=gf_start,
                    end_date=gf_end,
                    save_to_db=True
                )
                
                st.success("导入成功！")
                
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("睡眠记录", len(data.get("sleep", [])))
                with col2:
                    st.metric("活动记录", len(data.get("activity", [])))
                with col3:
                    st.metric("心率记录", len(data.get("heart_rate", [])))
                with col4:
                    st.metric("体重记录", len(data.get("weight", [])))
    
    st.markdown("---")
    st.info("💡 提示: 实际项目中，您需要连接真实的 Apple Health/Google Fit API。目前使用模拟器生成数据用于演示。")


if __name__ == "__main__":
    main()
