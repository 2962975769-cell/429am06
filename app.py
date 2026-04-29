import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional
from enum import Enum

from config.constants import SyncStatus
from core.exceptions import ValidationError, AuthenticationError, SyncError
from core.logger import get_logger
from core.validators import (
    validate_sleep_record, validate_activity_record,
    validate_heart_rate_record, validate_weight_record
)

from auth.service import UserService
from auth.models import User, ApiCredential, UserProfile

from data.database import DatabaseManager, get_db_manager

from analysis.ml_models import (
    HealthPredictor, train_models,
    SleepPredictor, HeartRatePredictor, TrendPredictor
)

from apis.syncer import DataSyncer
from apis.apple_health import AppleHealthAPI
from apis.google_fit import GoogleFitAPI

from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, WeightRecord
)

from analyzer import HealthAnalyzer
from report_generator import WeeklyReportGenerator

st.set_page_config(
    page_title="个人健康数据仪表盘",
    page_icon="❤️",
    layout="wide",
    initial_sidebar_state="expanded"
)

logger = get_logger()


class PageState(Enum):
    LOGIN = "login"
    REGISTER = "register"
    MAIN = "main"


def init_session_state():
    if "page_state" not in st.session_state:
        st.session_state.page_state = PageState.LOGIN
    
    if "user" not in st.session_state:
        st.session_state.user = None
    
    if "user_id" not in st.session_state:
        st.session_state.user_id = 1
    
    if "token" not in st.session_state:
        st.session_state.token = None


@st.cache_resource
def get_services():
    db = get_db_manager()
    user_service = UserService(db)
    analyzer = HealthAnalyzer(db)
    reporter = WeeklyReportGenerator(db)
    predictor = HealthPredictor(db)
    
    return db, user_service, analyzer, reporter, predictor


def show_login_page():
    st.title("🔐 欢迎使用健康数据仪表盘")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown("---")
        st.subheader("用户登录")
        
        username = st.text_input("用户名", key="login_username")
        password = st.text_input("密码", type="password", key="login_password")
        
        col_login, col_register = st.columns(2)
        
        with col_login:
            if st.button("登录", type="primary", use_container_width=True):
                if not username or not password:
                    st.error("请输入用户名和密码")
                else:
                    db, user_service, _, _, _ = get_services()
                    
                    try:
                        result = user_service.authenticate_user(username, password)
                        
                        st.session_state.user = result["user"]
                        st.session_state.user_id = result["user"].user_id
                        st.session_state.token = result["token"]
                        st.session_state.page_state = PageState.MAIN
                        
                        st.success("登录成功！")
                        st.rerun()
                        
                    except AuthenticationError as e:
                        st.error(str(e))
                    except Exception as e:
                        logger.log_exception("登录失败", e)
                        st.error(f"登录失败: {str(e)}")
        
        with col_register:
            if st.button("注册新用户", use_container_width=True):
                st.session_state.page_state = PageState.REGISTER
                st.rerun()
        
        st.markdown("---")
        st.info("默认测试账号: admin / admin123")
        
        with st.expander("使用游客模式体验"):
            st.write("游客模式下，数据将存储在默认用户账户中")
            if st.button("进入游客模式"):
                st.session_state.user_id = 1
                st.session_state.page_state = PageState.MAIN
                st.rerun()


def show_register_page():
    st.title("🔐 用户注册")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown("---")
        st.subheader("创建新账户")
        
        username = st.text_input("用户名", key="reg_username")
        email = st.text_input("邮箱", key="reg_email")
        password = st.text_input("密码", type="password", key="reg_password")
        confirm_password = st.text_input("确认密码", type="password", key="reg_confirm")
        
        display_name = st.text_input("显示名称", key="reg_display_name")
        
        col_back, col_register = st.columns(2)
        
        with col_back:
            if st.button("返回登录", use_container_width=True):
                st.session_state.page_state = PageState.LOGIN
                st.rerun()
        
        with col_register:
            if st.button("注册", type="primary", use_container_width=True):
                if not username or not password:
                    st.error("用户名和密码为必填项")
                elif password != confirm_password:
                    st.error("两次输入的密码不一致")
                elif len(password) < 6:
                    st.error("密码至少需要6个字符")
                else:
                    db, user_service, _, _, _ = get_services()
                    
                    try:
                        user = user_service.register_user(
                            username=username,
                            password=password,
                            email=email,
                            display_name=display_name
                        )
                        
                        st.success(f"注册成功！欢迎，{user.username}")
                        st.session_state.page_state = PageState.LOGIN
                        st.rerun()
                        
                    except Exception as e:
                        logger.log_exception("注册失败", e)
                        st.error(f"注册失败: {str(e)}")


def show_main_app():
    db, user_service, analyzer, reporter, predictor = get_services()
    
    user_id = st.session_state.user_id
    user = st.session_state.user
    
    st.title("❤️ 个人健康数据仪表盘")
    
    with st.sidebar:
        if user:
            st.markdown(f"**当前用户**: {user.display_name or user.username}")
            st.markdown(f"**角色**: {user.role}")
            
            if st.button("退出登录"):
                st.session_state.page_state = PageState.LOGIN
                st.session_state.user = None
                st.session_state.user_id = 1
                st.session_state.token = None
                st.rerun()
        else:
            st.markdown("**模式**: 游客模式")
            st.info("登录后可启用多用户和API同步功能")
        
        st.markdown("---")
        
        page = st.selectbox(
            "导航",
            [
                "📊 数据概览",
                "📈 趋势分析",
                "🔗 关联分析",
                "🤖 AI预测",
                "📋 健康周报",
                "🔄 数据同步",
                "🗂️ 数据管理",
                "📥 导入数据",
                "👤 账户设置"
            ]
        )
    
    page_mapping = {
        "📊 数据概览": show_overview,
        "📈 趋势分析": show_trends,
        "🔗 关联分析": show_correlations,
        "🤖 AI预测": show_ai_prediction,
        "📋 健康周报": show_weekly_report,
        "🔄 数据同步": show_data_sync,
        "🗂️ 数据管理": show_data_management,
        "📥 导入数据": show_data_import,
        "👤 账户设置": show_account_settings
    }
    
    page_func = page_mapping.get(page)
    if page_func:
        page_func(db, analyzer, reporter, predictor, user_id)


def show_overview(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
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


def show_trends(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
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


def show_correlations(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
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


def show_ai_prediction(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
    st.header("🤖 AI健康预测与分析")
    
    tab1, tab2, tab3, tab4 = st.tabs([
        "睡眠预测", "心率影响预测", "趋势预测", "异常检测"
    ])
    
    with tab1:
        st.subheader("睡眠预测")
        
        try:
            if st.button("训练睡眠预测模型", key="train_sleep"):
                with st.spinner("正在训练模型..."):
                    results = train_models(db, force_retrain=True)
                    st.success("模型训练完成！")
                    st.json(results)
            
            st.markdown("---")
            st.subheader("预测下一晚上的睡眠时长")
            
            if st.button("执行预测", type="primary"):
                with st.spinner("正在进行预测..."):
                    try:
                        result = predictor.predict_next_day_sleep()
                        
                        col1, col2, col3 = st.columns(3)
                        
                        with col1:
                            st.metric(
                                "预测睡眠时长",
                                f"{result.value} 小时",
                                delta=None
                            )
                        
                        with col2:
                            st.metric(
                                "置信度",
                                f"{result.confidence * 100:.1f}%"
                            )
                        
                        with col3:
                            st.metric(
                                "预测类型",
                                result.model_info.get("type", "unknown")
                            )
                        
                        if result.uncertainty:
                            st.info(f"预测范围: {result.uncertainty['lower']} - {result.uncertainty['upper']} 小时")
                        
                        st.markdown("---")
                        st.subheader("历史数据")
                        if result.historical_data is not None and not result.historical_data.empty:
                            hist_df = result.historical_data.copy()
                            if 'sleep_total_minutes' in hist_df.columns:
                                fig = px.line(
                                    hist_df, x="date", y="sleep_total_minutes",
                                    title="最近30天睡眠历史",
                                    labels={"sleep_total_minutes": "睡眠时长 (分钟)", "date": "日期"}
                                )
                                st.plotly_chart(fig, use_container_width=True)
                    
                    except Exception as e:
                        logger.log_exception("睡眠预测失败", e)
                        st.warning(f"预测时出现问题: {str(e)}")
                        st.info("可能需要更多历史数据才能进行准确预测")
        
        except Exception as e:
            logger.log_exception("AI预测模块异常", e)
            st.error(f"AI预测模块异常: {str(e)}")
    
    with tab2:
        st.subheader("生活方式对心率的影响预测")
        
        col1, col2 = st.columns(2)
        with col1:
            sleep_hours = st.slider("计划睡眠时长 (小时)", 3.0, 12.0, 7.0, 0.5)
        with col2:
            steps = st.slider("计划每日步数", 0, 20000, 8000, 500)
        
        if st.button("预测对心率的影响", key="predict_hr"):
            try:
                result = predictor.predict_hr_effect(sleep_hours, steps)
                
                st.success("预测完成！")
                
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    st.metric(
                        "预测静息心率",
                        f"{result.value} BPM",
                        delta=None
                    )
                
                with col2:
                    st.metric(
                        "置信度",
                        f"{result.confidence * 100:.1f}%"
                    )
                
                with col3:
                    if result.uncertainty:
                        st.metric(
                            "预测范围",
                            f"{result.uncertainty['lower']} - {result.uncertainty['upper']} BPM"
                        )
                
                st.markdown("---")
                st.subheader("预测依据")
                st.json(result.model_info)
            
            except Exception as e:
                logger.log_exception("心率预测失败", e)
                st.error(f"预测失败: {str(e)}")
    
    with tab3:
        st.subheader("健康趋势预测")
        
        metric_map = {
            "睡眠时长": "sleep",
            "每日步数": "activity",
            "静息心率": "heart_rate",
            "体重": "weight"
        }
        
        col1, col2 = st.columns(2)
        with col1:
            metric = st.selectbox("选择指标", list(metric_map.keys()))
        with col2:
            days_ahead = st.slider("预测天数", 1, 14, 7)
        
        if st.button("预测趋势", key="predict_trend"):
            try:
                trend_predictor = TrendPredictor(db)
                result = trend_predictor.predict_trend(
                    metric_map[metric],
                    days_ahead=days_ahead
                )
                
                st.success(f"趋势预测完成！")
                
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    st.metric(
                        "预测方法",
                        result.get("prediction_type", "unknown")
                    )
                
                with col2:
                    st.metric(
                        "趋势方向",
                        result.get("trend_direction", "稳定")
                    )
                
                with col3:
                    st.metric(
                        "变化斜率",
                        f"{result.get('trend_slope', 0):.4f}"
                    )
                
                st.markdown("---")
                st.subheader(f"未来 {days_ahead} 天预测值")
                
                pred_dates = [date.today() + timedelta(days=i+1) for i in range(days_ahead)]
                pred_values = result.get("predicted_values", [])
                
                if pred_values:
                    pred_df = pd.DataFrame({
                        "日期": pred_dates,
                        "预测值": pred_values
                    })
                    
                    fig = px.line(
                        pred_df, x="日期", y="预测值",
                        title=f"{metric} 未来 {days_ahead} 天预测",
                        markers=True
                    )
                    st.plotly_chart(fig, use_container_width=True)
                    
                    st.dataframe(pred_df, use_container_width=True)
            
            except Exception as e:
                logger.log_exception("趋势预测失败", e)
                st.error(f"预测失败: {str(e)}")
    
    with tab4:
        st.subheader("异常检测")
        
        if st.button("检测睡眠异常", key="detect_anomalies"):
            with st.spinner("正在分析..."):
                anomalies = predictor.detect_anomalies()
                
                sleep_anomalies = anomalies.get("sleep", [])
                
                if not sleep_anomalies:
                    st.success("未检测到异常睡眠模式！")
                else:
                    st.warning(f"检测到 {len(sleep_anomalies)} 个异常模式！")
                    
                    for i, anomaly in enumerate(sleep_anomalies, 1):
                        with st.expander(
                            f"异常 {i} - {anomaly.timestamp} "
                            f"[{anomaly.severity.upper()}]"
                        ):
                            col1, col2, col3 = st.columns(3)
                            
                            with col1:
                                st.metric("实际值", f"{anomaly.value} 小时")
                            with col2:
                                st.metric("预期值", f"{anomaly.expected_value} 小时")
                            with col3:
                                st.metric(
                                    "偏离程度",
                                    f"{anomaly.deviation_percent:.1f}%",
                                    delta=None
                                )
                            
                            st.markdown("**建议:**")
                            for rec in anomaly.recommendations:
                                st.markdown(f"- {rec}")


def show_weekly_report(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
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


def show_data_sync(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
    st.header("🔄 数据同步")
    
    syncer = DataSyncer(user_id, db)
    
    tab1, tab2, tab3 = st.tabs(["同步设置", "执行同步", "同步历史"])
    
    with tab1:
        st.subheader("已连接的数据源")
        
        connected = syncer.get_connected_providers()
        all_providers = syncer.get_available_providers()
        
        provider_names = {
            "apple_health": "Apple Health",
            "google_fit": "Google Fit"
        }
        
        for provider in all_providers:
            provider_name = provider_names.get(provider, provider)
            is_connected = provider in connected
            
            with st.expander(f"{provider_name} - {'已连接' if is_connected else '未连接'}"):
                if is_connected:
                    st.success(f"{provider_name} 已连接")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button(f"断开 {provider_name}", key=f"disconnect_{provider}"):
                            st.info("断开连接功能开发中...")
                else:
                    st.warning(f"{provider_name} 未连接")
                    
                    st.markdown("""
                    **连接步骤** (目前使用模拟模式):
                    1. 点击下方按钮直接使用模拟数据
                    2. 模拟数据将自动生成用于测试
                    
                    实际生产环境需要:
                    - OAuth2 授权
                    - API 密钥配置
                    """)
                    
                    if st.button(f"启用 {provider_name} 模拟模式", key=f"enable_{provider}"):
                        st.success(f"{provider_name} 模拟模式已启用！")
    
    with tab2:
        st.subheader("执行同步")
        
        col1, col2 = st.columns(2)
        with col1:
            sync_start = st.date_input("开始日期", date.today() - timedelta(days=14))
        with col2:
            sync_end = st.date_input("结束日期", date.today())
        
        col1, col2 = st.columns(2)
        with col1:
            use_simulation = st.checkbox("使用模拟数据", value=True, help="开启后将生成模拟数据用于测试")
        with col2:
            parallel_sync = st.checkbox("并行同步", value=False)
        
        if st.button("开始同步", type="primary", use_container_width=True):
            with st.spinner("正在同步数据..."):
                try:
                    results = syncer.sync_all(
                        start_date=sync_start,
                        end_date=sync_end,
                        use_simulation=use_simulation,
                        parallel=parallel_sync
                    )
                    
                    if not results:
                        st.warning("没有连接的数据源")
                    else:
                        st.success("同步完成！")
                        
                        for provider, result in results.items():
                            provider_name = provider_names.get(provider, provider)
                            
                            with st.expander(
                                f"{provider_name} - "
                                f"{'成功' if result.status == SyncStatus.COMPLETED.value else '失败'}",
                                expanded=True
                            ):
                                if result.status == SyncStatus.COMPLETED.value:
                                    col1, col2, col3 = st.columns(3)
                                    
                                    with col1:
                                        st.metric("处理记录", result.records_processed)
                                    with col2:
                                        st.metric("新增记录", result.records_added)
                                    with col3:
                                        st.metric("更新记录", result.records_updated)
                                    
                                    if result.records_failed > 0:
                                        st.warning(f"失败记录: {result.records_failed}")
                                else:
                                    st.error(f"同步失败: {result.error_message}")
                
                except Exception as e:
                    logger.log_exception("同步失败", e)
                    st.error(f"同步过程中出现错误: {str(e)}")
        
        st.markdown("---")
        st.subheader("单独数据源同步")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("同步 Apple Health", use_container_width=True):
                with st.spinner("同步中..."):
                    try:
                        result = syncer.sync_provider(
                            "apple_health",
                            start_date=sync_start,
                            end_date=sync_end,
                            use_simulation=use_simulation
                        )
                        
                        if result.status == SyncStatus.COMPLETED.value:
                            st.success(f"Apple Health 同步完成: {result.records_processed} 条记录")
                        else:
                            st.error(f"同步失败: {result.error_message}")
                    except Exception as e:
                        st.error(f"同步异常: {str(e)}")
        
        with col2:
            if st.button("同步 Google Fit", use_container_width=True):
                with st.spinner("同步中..."):
                    try:
                        result = syncer.sync_provider(
                            "google_fit",
                            start_date=sync_start,
                            end_date=sync_end,
                            use_simulation=use_simulation
                        )
                        
                        if result.status == SyncStatus.COMPLETED.value:
                            st.success(f"Google Fit 同步完成: {result.records_processed} 条记录")
                        else:
                            st.error(f"同步失败: {result.error_message}")
                    except Exception as e:
                        st.error(f"同步异常: {str(e)}")
    
    with tab3:
        st.subheader("同步历史")
        st.info("同步历史记录功能开发中...")
        
        st.markdown("""
        已规划功能:
        - 显示最近同步记录
        - 同步状态和详细信息
        - 失败记录重传
        - 数据冲突解决
        """)


def show_data_management(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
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
        
        try:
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
                    
                    validation = validate_sleep_record(record, raise_error=False)
                    if validation.is_valid:
                        db.save_sleep_record(record, user_id=user_id)
                        st.success("睡眠记录保存成功！")
                    else:
                        st.error(f"数据验证失败: {validation.errors}")
            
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
                    
                    validation = validate_activity_record(record, raise_error=False)
                    if validation.is_valid:
                        db.save_activity_record(record, user_id=user_id)
                        st.success("活动记录保存成功！")
                    else:
                        st.error(f"数据验证失败: {validation.errors}")
            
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
                    
                    validation = validate_heart_rate_record(record, raise_error=False)
                    if validation.is_valid:
                        db.save_heart_rate_record(record, user_id=user_id)
                        st.success("心率记录保存成功！")
                    else:
                        st.error(f"数据验证失败: {validation.errors}")
            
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
                    
                    validation = validate_weight_record(record, raise_error=False)
                    if validation.is_valid:
                        db.save_weight_record(record, user_id=user_id)
                        st.success("体重记录保存成功！")
                    else:
                        st.error(f"数据验证失败: {validation.errors}")
        
        except ValidationError as e:
            st.error(f"数据验证错误: {e.message}")
        except Exception as e:
            logger.log_exception("保存记录失败", e)
            st.error(f"保存失败: {str(e)}")
    
    with tab2:
        st.subheader(f"查看{record_type}数据")
        
        col1, col2 = st.columns(2)
        with col1:
            view_start = st.date_input("开始日期", date.today() - timedelta(days=30))
        with col2:
            view_end = st.date_input("结束日期", date.today())
        
        if record_code == "sleep":
            records = db.get_sleep_records(view_start, view_end, user_id=user_id)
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
            records = db.get_activity_records(view_start, view_end, user_id=user_id)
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
            records = db.get_heart_rate_records(view_start, view_end, user_id=user_id)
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
            records = db.get_weight_records(view_start, view_end, user_id=user_id)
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


def show_data_import(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
    st.header("📥 数据导入")
    
    st.markdown("""
    此页面允许您从不同来源导入健康数据。目前支持:
    - **模拟数据生成**: 用于测试和演示
    - **Apple Health 模拟**: 模拟从 Apple Health 导入
    - **Google Fit 模拟**: 模拟从 Google Fit 导入
    """)
    
    tab1, tab2, tab3 = st.tabs(["生成模拟数据", "模拟Apple Health", "模拟Google Fit"])
    
    with tab1:
        st.subheader("生成测试数据")
        
        days = st.slider("生成天数", min_value=7, max_value=90, value=30)
        
        if st.button("生成模拟数据", type="primary"):
            with st.spinner(f"正在生成 {days} 天的健康数据..."):
                from data_collector import DataCollector
                collector = DataCollector(db)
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
                syncer = DataSyncer(user_id, db)
                result = syncer.sync_provider(
                    "apple_health",
                    start_date=ah_start,
                    end_date=ah_end,
                    use_simulation=True
                )
                
                if result.status == SyncStatus.COMPLETED.value:
                    st.success("导入成功！")
                    
                    col1, col2, col3, col4 = st.columns(4)
                    with col1:
                        st.metric("睡眠记录", result.metadata.get('sleep_count', 0) if result.metadata else 0)
                    with col2:
                        st.metric("活动记录", result.metadata.get('activity_count', 0) if result.metadata else 0)
                    with col3:
                        st.metric("心率记录", result.metadata.get('heart_rate_count', 0) if result.metadata else 0)
                    with col4:
                        st.metric("体重记录", result.metadata.get('weight_count', 0) if result.metadata else 0)
                else:
                    st.error(f"导入失败: {result.error_message}")
    
    with tab3:
        st.subheader("模拟 Google Fit 数据")
        
        col1, col2 = st.columns(2)
        with col1:
            gf_start = st.date_input("开始日期", date.today() - timedelta(days=14), key="gf_start")
        with col2:
            gf_end = st.date_input("结束日期", date.today(), key="gf_end")
        
        if st.button("从 Google Fit 导入"):
            with st.spinner("正在从 Google Fit 导入数据..."):
                syncer = DataSyncer(user_id, db)
                result = syncer.sync_provider(
                    "google_fit",
                    start_date=gf_start,
                    end_date=gf_end,
                    use_simulation=True
                )
                
                if result.status == SyncStatus.COMPLETED.value:
                    st.success("导入成功！")
                    
                    col1, col2, col3, col4 = st.columns(4)
                    with col1:
                        st.metric("睡眠记录", result.metadata.get('sleep_count', 0) if result.metadata else 0)
                    with col2:
                        st.metric("活动记录", result.metadata.get('activity_count', 0) if result.metadata else 0)
                    with col3:
                        st.metric("心率记录", result.metadata.get('heart_rate_count', 0) if result.metadata else 0)
                    with col4:
                        st.metric("体重记录", result.metadata.get('weight_count', 0) if result.metadata else 0)
                else:
                    st.error(f"导入失败: {result.error_message}")
    
    st.markdown("---")
    st.info("💡 提示: 实际项目中，您需要连接真实的 Apple Health/Google Fit API。目前使用模拟器生成数据用于演示。")


def show_account_settings(db: DatabaseManager, analyzer, reporter, predictor, user_id: int):
    st.header("👤 账户设置")
    
    if not st.session_state.user:
        st.warning("请先登录以访问账户设置")
        st.info("游客模式下，数据存储在默认账户中")
        return
    
    user = st.session_state.user
    _, user_service, _, _, _ = get_services()
    
    tab1, tab2, tab3 = st.tabs(["个人信息", "安全设置", "数据管理"])
    
    with tab1:
        st.subheader("个人信息")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.metric("用户名", user.username)
            st.metric("用户ID", user.user_id)
        
        with col2:
            st.metric("角色", user.role)
            st.metric("创建时间", str(user.created_at)[:10] if user.created_at else "N/A")
        
        st.markdown("---")
        
        st.subheader("编辑个人信息")
        
        new_display_name = st.text_input(
            "显示名称",
            value=user.display_name or ""
        )
        
        new_email = st.text_input(
            "邮箱",
            value=user.email or ""
        )
        
        if st.button("更新信息"):
            try:
                updated = user_service.update_user(
                    user.user_id,
                    display_name=new_display_name if new_display_name else None,
                    email=new_email if new_email else None
                )
                
                if updated:
                    st.session_state.user = user_service.get_user_by_id(user.user_id)
                    st.success("信息更新成功！")
                    st.rerun()
                else:
                    st.warning("没有任何更改")
            
            except Exception as e:
                logger.log_exception("更新用户信息失败", e)
                st.error(f"更新失败: {str(e)}")
    
    with tab2:
        st.subheader("安全设置")
        
        st.markdown("### 修改密码")
        
        current_password = st.text_input("当前密码", type="password")
        new_password = st.text_input("新密码", type="password")
        confirm_password = st.text_input("确认新密码", type="password")
        
        if st.button("修改密码"):
            if not current_password:
                st.error("请输入当前密码")
            elif not new_password or not confirm_password:
                st.error("请输入新密码并确认")
            elif new_password != confirm_password:
                st.error("两次输入的新密码不一致")
            elif len(new_password) < 6:
                st.error("新密码至少需要6个字符")
            else:
                try:
                    success = user_service.change_password(
                        user.user_id,
                        current_password,
                        new_password
                    )
                    
                    if success:
                        st.success("密码修改成功！")
                    else:
                        st.error("当前密码不正确")
                
                except Exception as e:
                    logger.log_exception("修改密码失败", e)
                    st.error(f"修改密码失败: {str(e)}")
    
    with tab3:
        st.subheader("数据管理")
        
        st.markdown("### 数据统计")
        
        col1, col2, col3, col4 = st.columns(4)
        
        sleep_count = len(db.get_sleep_records(user_id=user_id))
        activity_count = len(db.get_activity_records(user_id=user_id))
        hr_count = len(db.get_heart_rate_records(user_id=user_id))
        weight_count = len(db.get_weight_records(user_id=user_id))
        
        with col1:
            st.metric("睡眠记录", sleep_count)
        with col2:
            st.metric("活动记录", activity_count)
        with col3:
            st.metric("心率记录", hr_count)
        with col4:
            st.metric("体重记录", weight_count)
        
        st.markdown("---")
        st.markdown("### 危险区域")
        
        st.warning("以下操作不可逆，请谨慎操作！")
        
        if st.button("导出所有数据"):
            st.info("数据导出功能开发中...")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("清空所有数据", type="secondary"):
                st.warning("此操作将删除您的所有健康数据！")
                if st.checkbox("我确认要删除所有数据"):
                    try:
                        db.delete_user_data(user_id)
                        st.success("数据已清空")
                    except Exception as e:
                        logger.log_exception("清空数据失败", e)
                        st.error(f"操作失败: {str(e)}")
        
        with col2:
            if st.button("删除账户", type="primary"):
                st.error("此操作将永久删除您的账户！")
                st.info("账户删除功能需要额外确认，暂未开放")


def main():
    init_session_state()
    
    db, user_service, _, _, _ = get_services()
    
    if user_service.get_user_by_id(1) is None:
        try:
            user_service.register_user(
                username="admin",
                password="admin123",
                email="admin@example.com",
                display_name="管理员"
            )
            logger.info("默认管理员账户已创建: admin / admin123")
        except Exception as e:
            logger.warning(f"创建默认账户时出错 (可能已存在): {e}")
    
    if st.session_state.page_state == PageState.LOGIN:
        show_login_page()
    elif st.session_state.page_state == PageState.REGISTER:
        show_register_page()
    else:
        show_main_app()


if __name__ == "__main__":
    main()
