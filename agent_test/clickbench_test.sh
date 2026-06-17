#!/bin/bash

# =============================================================================
# TPC-H 和 ClickBench 基准测试脚本
# 支持多分支切换、编译、安装和测试
# =============================================================================

set -e

# --------------------------- 配置区域 --------------------------------------
# 分支列表 - 可以根据需要修改
BRANCHES=("stage3_qwen_think_skill")

# PostgreSQL 源码目录
PG_SOURCE_DIR="/home/user/postgres"

# 安装目录
PG_INSTALL_DIR="/home/user/pg_local"

# 数据库配置
Host="127.0.0.1"
port="5432"
database="postgres"
username="postgres"

# TPC-H 配置
tpch_query_path="/home/user/Task/batch_exec_test/question/tpch_query"
tpch_output_path="/home/user/Task/output"

# ClickBench 配置
clickbench_query_path="/home/user/Task/batch_exec_test/question/clickbench/new_define_queries"
clickbench_output_path="/home/user/Task/output/clickbench"

# 测试类型：tpch, clickbench, both
TEST_TYPE="clickbench"

# 是否保留现有数据（跳过 initdb）
SKIP_INITDB=true

# --------------------------------------------------------------------------

# 打印带时间的日志
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1"
}

# 打印分隔线
print_separator() {
    echo "============================================================================="
}

# 检查目录是否存在
check_dirs() {
    if [ ! -d "$PG_SOURCE_DIR" ]; then
        log "错误：PostgreSQL 源码目录不存在：$PG_SOURCE_DIR"
        exit 1
    fi
}

# 切换到指定分支
checkout_branch() {
    local branch=$1
    log "切换到分支：$branch"
    cd "$PG_SOURCE_DIR"

    # 检查分支是否存在
    if ! git rev-parse --verify "$branch" >/dev/null 2>&1; then
        log "错误：分支 $branch 不存在"
        return 1
    fi


    # 切换分支
    git checkout "$branch" > /dev/null
    log "成功切换到分支：$branch"
}

# 编译 PostgreSQL
compile_pg() {
    log "开始编译 PostgreSQL..."
    cd "$PG_SOURCE_DIR"

    # 编译
    log "执行 make..."
    make clean > /dev/null
    make -j128 > /dev/null

    # 安装
    log "执行 make install..."
    make install > /dev/null

    log "PostgreSQL 编译安装完成"
}

# 初始化数据库
init_database() {
    if [ "$SKIP_INITDB" = true ]; then
        log "跳过数据库初始化..."
        return
    fi

    log "初始化数据库..."

    # 创建数据目录
    DATA_DIR="$PG_INSTALL_DIR/data"
    rm -rf "$DATA_DIR"
    mkdir -p "$DATA_DIR"

    # 初始化
    "$PG_INSTALL_DIR/bin/initdb" -D "$DATA_DIR"

    log "数据库初始化完成"
}

# 启动 PostgreSQL 服务
start_postgres() {
    log "启动 PostgreSQL 服务..."
    DATA_DIR="/home/user/pg_data"

    # 停止可能正在运行的实例
    stop_postgres 2>/dev/null || true

    "$PG_INSTALL_DIR/bin/pg_ctl" -D "$DATA_DIR" -l "$PG_INSTALL_DIR/postgres.log" start

    # 等待服务启动
    sleep 30

    # 检查服务是否正常启动
    if "$PG_INSTALL_DIR/bin/psql" -d "$database" -c "SELECT 1;" >/dev/null 2>&1; then
        log "PostgreSQL 服务启动成功"
        return 0
    fi

    log "错误：PostgreSQL 服务启动超时"
    return 1
}

# 停止 PostgreSQL 服务
stop_postgres() {
    log "停止 PostgreSQL 服务..."
    DATA_DIR="/home/user/pg_data"

    if [ -f "$DATA_DIR/postmaster.pid" ]; then
        "$PG_INSTALL_DIR/bin/pg_ctl" stop -D "$DATA_DIR"
        log "PostgreSQL 服务已停止"
    else
        log "PostgreSQL 服务未运行"
    fi
}

# 执行 TPC-H 测试
run_tpch_test() {
    log "开始执行 TPC-H 测试..."

    local total_cost=0
    local output_path="$tpch_output_path/$(date +%Y%m%d_%H%M%S)_tpch"
    mkdir -p "$output_path"

    for i in {1..22}; do
        local begin_time=$(date +%s%3N)

        log "执行查询 Q$i..."
        "$PG_INSTALL_DIR/bin/psql"-d "$database" -f "$tpch_query_path/q${i}.sql" > "$output_path/log_q${i}.out" 2>&1

        local end_time=$(date +%s%3N)
        local cost=$((end_time - begin_time))
        total_cost=$((total_cost + cost))

        # 检查输出文件中是否包含 "ERROR" 来判断是否执行成功
        if grep -q "ERROR" "$output_path/log_q${i}.out"; then
            printf 'Q%02d: FAIL, cost: %dms, totalCost: %dms\n' "$i" "$cost" "$total_cost"
        else
            printf 'Q%02d: SUCC, cost: %dms, totalCost: %dms\n' "$i" "$cost" "$total_cost"
        fi
    done

    # 保存汇总报告
    echo "TPC-H 测试汇总" > "$output_path/summary.txt"
    echo "分支：$(git -C "$PG_SOURCE_DIR" rev-parse --abbrev-ref HEAD)" >> "$output_path/summary.txt"
    echo "总耗时：${total_cost}ms" >> "$output_path/summary.txt"

    log "TPC-H 测试完成，总耗时：${total_cost}ms"
    echo "$total_cost"
}

# 执行 ClickBench 测试
run_clickbench_test() {
    log "开始执行 ClickBench 测试..."

    local total_cost=0
    local query_count=0
    local success_count=0
    local output_path="$clickbench_output_path/$(date +%Y%m%d_%H%M%S)_clickbench"
    mkdir -p "$output_path"

    # 检查查询目录是否存在
    if [ ! -d "$clickbench_query_path" ]; then
        log "警告：ClickBench 查询目录不存在：$clickbench_query_path"
        log "尝试使用默认查询列表..."

        # 尝试执行标准的 clickbench 查询
        for i in {0..42}; do
            local query_file="$clickbench_query_path/clickbench_q${i}.sql"
            if [ -f "$query_file" ]; then
                query_count=$((query_count + 1))
            fi
        done

        if [ $query_count -eq 0 ]; then
            log "错误：未找到 ClickBench 查询文件"
            return 1
        fi
    else
        # 统计查询文件数量
        query_count=$(find "$clickbench_query_path" -name "*.sql" | wc -l)
    fi

    log "找到 $query_count 个 ClickBench 查询"

    # 执行所有查询
    local q=0
    for query_file in "$clickbench_query_path"/*.sql; do
        if [ -f "$query_file" ]; then
            local filename=$(basename "$query_file")
            local begin_time=$(date +%s%3N)

            log "执行查询 $filename..."
            "$PG_INSTALL_DIR/bin/psql" -h "$Host" -p "$port" -d "$database" -f "$query_file" > "$output_path/${filename}.out" 2>&1

            local end_time=$(date +%s%3N)
            local cost=$((end_time - begin_time))
            total_cost=$((total_cost + cost))

            # 检查输出文件中是否包含 "ERROR" 来判断是否执行成功
            if grep -q "ERROR" "$output_path/${filename}.out"; then
                printf '%s: FAIL, cost: %dms\n' "$filename" "$cost"
            else
                printf '%s: SUCC, cost: %dms\n' "$filename" "$cost"
                success_count=$((success_count + 1))
            fi
            q=$((q + 1))
        fi
    done

    # 保存汇总报告
    local current_branch=$(git -C "$PG_SOURCE_DIR" rev-parse --abbrev-ref HEAD)
    {
        echo "ClickBench 测试汇总"
        echo "==============="
        echo "测试时间：$(date '+%Y-%m-%d %H:%M:%S')"
        echo "分支：$current_branch"
        echo "查询总数：$q"
        echo "成功数量：$success_count"
        echo "失败数量：$((q - success_count))"
        echo "总耗时：${total_cost}ms"
        echo "平均耗时：$((total_cost / (q > 0 ? q : 1)))ms"
    } > "$output_path/summary.txt"

    log "ClickBench 测试完成，总耗时：${total_cost}ms, 成功：$success_count/$q"
    echo "$total_cost"
}

# 在指定分支上执行测试
run_test_on_branch() {
    local branch=$1

    print_separator
    log "开始在分支 [$branch] 上执行测试"
    print_separator

    # 1. 切换分支
    if ! checkout_branch "$branch"; then
        log "错误：无法切换到分支 $branch，跳过"
        return 1
    fi

    # 2. 编译安装
    compile_pg

    # 3. 初始化数据库
    init_database

    # 4. 启动服务
    start_postgres

    # 5. 执行测试
    local tpch_result=0
    local clickbench_result=0

    if [ "$TEST_TYPE" = "tpch" ] || [ "$TEST_TYPE" = "both" ]; then
        tpch_result=$(run_tpch_test)
    fi

    if [ "$TEST_TYPE" = "clickbench" ] || [ "$TEST_TYPE" = "both" ]; then
        clickbench_result=$(run_clickbench_test)
    fi

    # 6. 停止服务
    stop_postgres

    # 记录结果
    RESULTS["$branch"]="$tpch_result|$clickbench_result"

    log "分支 [$branch] 测试完成"
}

# 打印汇总报告
print_summary() {
    print_separator
    echo "                           测试汇总报告"
    print_separator

    printf "%-20s %-15s %-15s\n" "分支" "TPC-H 总耗时 (ms)" "ClickBench 总耗时 (ms)"
    echo "-----------------------------------------------------------------------------"

    for branch in "${!RESULTS[@]}"; do
        IFS='|' read -r tpch clickbench <<< "${RESULTS[$branch]}"
        printf "%-20s %-15s %-15s\n" "$branch" "${tpch:-N/A}" "${clickbench:-N/A}"
    done

    print_separator
}

# 显示使用说明
show_usage() {
    cat << EOF
用法：$0 [选项]

选项:
    -b, --branches     分支列表，用逗号分隔，例如：main,v15,v16
    -t, --type         测试类型：tpch, clickbench, both (默认：both)
    -s, --source       PostgreSQL 源码目录 (默认：$PG_SOURCE_DIR)
    -i, --install      安装目录 (默认：$PG_INSTALL_DIR)
    -S, --skip-initdb  跳过数据库初始化（使用现有数据）
    -h, --help         显示此帮助信息

示例:
    $0 -b main,v15,v16
    $0 -b feature-branch -t clickbench
    $0 -b main,v15 -t tpch -S

EOF
}

# =============================================================================
# 主程序
# =============================================================================

# 关联数组存储结果
declare -A RESULTS

# 解析命令行参数
while [[ $# -gt 0 ]]; do
    case $1 in
        -b|--branches)
            IFS=',' read -ra BRANCHES <<< "$2"
            shift 2
            ;;
        -t|--type)
            TEST_TYPE="$2"
            shift 2
            ;;
        -s|--source)
            PG_SOURCE_DIR="$2"
            shift 2
            ;;
        -i|--install)
            PG_INSTALL_DIR="$2"
            shift 2
            ;;
        -S|--skip-initdb)
            SKIP_INITDB=true
            shift
            ;;
        -h|--help)
            show_usage
            exit 0
            ;;
        *)
            log "未知选项：$1"
            show_usage
            exit 1
            ;;
    esac
done

# 主流程
main() {
    print_separator
    echo "          TPC-H / ClickBench 多分支基准测试"
    print_separator

    log "配置信息:"
    log "  分支列表：${BRANCHES[*]}"
    log "  测试类型：$TEST_TYPE"
    log "  源码目录：$PG_SOURCE_DIR"
    log "  安装目录：$PG_INSTALL_DIR"

    # 检查必要目录
    check_dirs

    # 创建输出目录
    mkdir -p "$tpch_output_path"
    mkdir -p "$clickbench_output_path"

    # 遍历每个分支执行测试
    for branch in "${BRANCHES[@]}"; do
        run_test_on_branch "$branch"
    done

    # 打印汇总
    print_summary

    log "所有测试完成!"
}

# 执行主程序
main
