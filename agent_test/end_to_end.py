"""
端到端基准测试流程:
1. 运行 S1 (需求分析, 输出文件列表与设计细节)
2. 将 S1 返回的 result 填充到 S2 问题的 <files_and_details> 占位符
3. 运行 S2 (架构设计, 输出符号声明与方案)
4. 将 S2 返回的 result 填充到 S3 问题的 <solution> 占位符
5. 运行 S3 (代码生成)

为保证项目稳定性, 填充后的完整任务文件会输出到 DBC_Bench_out 目录.
"""

import os
import sys
import logging
import subprocess
import json
import glob
import re
import time
import argparse

# 将自定义包引入路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
import config

# 输出目录: 项目同级目录下的 DBC_Bench_out
OUTPUT_DIR = config.output_path

# 占位符
S2_PLACEHOLDER = "<files_and_details>"
S3_PLACEHOLDER = "<solution>"

# 配置日志
os.makedirs(OUTPUT_DIR, exist_ok=True)
logging.basicConfig(
    filename=os.path.join(OUTPUT_DIR, "end_to_end.log"),
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_end_to_end_tasks():
    """获取所有 end_to_end 任务编号 (T1, T2, ...)"""
    pattern = os.path.join(config.question_path, "end_to_end_T*_S1.md")
    files = glob.glob(pattern)
    task_nums = []
    for f in files:
        basename = os.path.basename(f)
        m = re.match(r'end_to_end_T(\d+)_S1\.md', basename)
        if m:
            task_nums.append(m.group(1))
    task_nums.sort()
    logger.info(f"find end_to_end tasks: {task_nums}")
    return task_nums


def build_suffix(model):
    """根据 model 与 config 标志构造输出文件后缀 (与现有输出命名一致)"""
    model_short = re.sub(r'[^a-zA-Z0-9]', '', model).lower()
    parts = [model_short]
    if config.use_skills:
        parts.append("skill")
    if config.use_think:
        parts.append("think")
    return "_".join(parts)


def build_claude_cmd(question_file, output_file, model, prompt, skill):
    """根据 config 构造 claude CLI 命令"""
    if config.use_think:
        if config.use_skills:
            cmd = (f"cat {question_file} | claude -p 'use skill . {prompt}' "
                   f"--output-format=json --model {model} --effort {config.effort} > {output_file}")
        else:
            cmd = (f"cat {question_file} | claude -p '{prompt}' "
                   f"--output-format=json --disable-slash-commands --model {model} "
                   f"--effort {config.effort} > {output_file}")
    else:
        if config.use_skills:
            cmd = (f"cat {question_file} | claude -p 'use skill . {prompt}' "
                   f"--output-format=json --model {model} > {output_file}")
        else:
            cmd = (f"cat {question_file} | claude -p '{prompt}' "
                   f"--output-format=json --disable-slash-commands --model {model} > {output_file}")
    return cmd


def checkout_branch(branchname):
    """切换到指定分支"""
    try:
        result = subprocess.run(
            f"git checkout {branchname}",
            shell=True, capture_output=True, text=True,
            timeout=300, cwd=config.workdir
        )
        if result.returncode != 0:
            logger.error(f"git checkout {branchname} failed: {result.stderr}")
            return False
        return True
    except Exception as e:
        logger.error(f"git checkout error: {e}")
        return False


def run_claude_stage(question_file, output_file, branchname, model, prompt, skill, timeout=600):
    """
    使用 claude CLI 运行单个 stage

    Returns:
        bool: 是否成功执行
    """
    cmd = build_claude_cmd(question_file, output_file, model, prompt, skill)
    logger.info(f"exec: {cmd}")

    if not checkout_branch(branchname):
        return False

    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
            timeout=timeout, cwd=config.workdir
        )
        if result.returncode != 0:
            logger.error(f"claude return code: {result.returncode}, stderr: {result.stderr}")
            return False
        logger.info(f"success output to: {output_file}")
        return True
    except subprocess.TimeoutExpired:
        logger.error(f"claude timeout after {timeout}s")
        return False
    except Exception as e:
        logger.error(f"exec error: {e}")
        return False


def parse_result(output_file):
    """读取 claude JSON 输出, 返回 result 文本及统计信息"""
    try:
        with open(output_file, 'r', encoding='utf-8') as f:
            data = json.loads(f.read())
        return {
            'result': data.get('result', ''),
            'total_cost_usd': data.get('total_cost_usd', 0),
            'duration_ms': data.get('duration_ms', 0),
            'is_error': data.get('is_error', False)
        }
    except Exception as e:
        logger.error(f"parse output {output_file} failed: {e}")
        return {'result': '', 'total_cost_usd': 0, 'duration_ms': 0, 'is_error': True}


def fill_template(template_path, placeholder, content, output_path):
    """将占位符替换为指定内容并保存为新文件, 保证原任务文件不被修改"""
    with open(template_path, 'r', encoding='utf-8') as f:
        text = f.read()
    if placeholder not in text:
        logger.warning(f"placeholder {placeholder} not found in {template_path}")
    new_text = text.replace(placeholder, content)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(new_text)
    logger.info(f"filled template saved: {output_path}")


def run_stage(question_file, output_file, branchname, model, prompt, skill, timeout=600):
    """统一的 stage 执行: 调用 claude -> 解析输出 -> 校验"""
    if not run_claude_stage(question_file, output_file, branchname, model, prompt, skill, timeout):
        return None
    parsed = parse_result(output_file)
    if parsed['is_error'] or not parsed['result']:
        logger.error(f"stage returned error or empty result, output: {output_file}")
        return None
    return parsed


def run_end_to_end_pipeline(task_num, model):
    """运行单个任务 (T{task_num}) 的 S1->S2->S3 端到端流程"""
    suffix = build_suffix(model)
    logger.info(f"========== start end_to_end T{task_num} (model={model}) ==========")
    summary = {
        'task': f"T{task_num}",
        'model': model,
        'stages': {},
        'success': False
    }

    # === S1: 需求分析, 输出文件列表与设计细节 ===
    s1_question = os.path.join(config.question_path, f"end_to_end_T{task_num}_S1.md")
    s1_output = os.path.join(OUTPUT_DIR, f"end_to_end_T{task_num}S1_{suffix}")
    s1_branch = f"end_to_end_q{task_num}"
    s1_prompt = "give me the files you need to modify and the design details"
    s1_parsed = run_stage(s1_question, s1_output, s1_branch, model, s1_prompt, None)
    if not s1_parsed:
        logger.error(f"T{task_num} S1 failed, abort pipeline")
        summary['stages']['S1'] = {'success': False}
        return summary
    summary['stages']['S1'] = {
        'success': True,
        'output': s1_output,
        'cost': s1_parsed['total_cost_usd'],
        'duration_ms': s1_parsed['duration_ms']
    }
    logger.info(f"S1 done, cost={s1_parsed['total_cost_usd']}, duration_ms={s1_parsed['duration_ms']}")

    # === 填充 S2 模板: 将 S1 的 result 注入 <files_and_details> ===
    s2_template = os.path.join(config.question_path, f"end_to_end_T{task_num}_S2.md")
    s2_filled = os.path.join(OUTPUT_DIR, f"end_to_end_T{task_num}_S2.md")
    fill_template(s2_template, S2_PLACEHOLDER, s1_parsed['result'], s2_filled)

    # === S2: 架构设计, 输出符号声明与方案 ===
    s2_output = os.path.join(OUTPUT_DIR, f"end_to_end_T{task_num}S2_{suffix}")
    s2_branch = f"end_to_end_q{task_num}"
    s2_prompt = ("return the functions and structs you need to change or add in json mode. "
                 "For easilier test, the json struct should start with <json> and end with </json>")
    s2_parsed = run_stage(s2_filled, s2_output, s2_branch, model, s2_prompt, None)
    if not s2_parsed:
        logger.error(f"T{task_num} S2 failed, abort pipeline")
        summary['stages']['S2'] = {'success': False}
        return summary
    summary['stages']['S2'] = {
        'success': True,
        'output': s2_output,
        'filled_template': s2_filled,
        'cost': s2_parsed['total_cost_usd'],
        'duration_ms': s2_parsed['duration_ms']
    }
    logger.info(f"S2 done, cost={s2_parsed['total_cost_usd']}, duration_ms={s2_parsed['duration_ms']}")

     # === 填充 S3 模板: 将 S2 的 result 注入 <solution> ===
    s3_template = os.path.join(config.question_path, f"end_to_end_T{task_num}_S3.md")
    s3_filled = os.path.join(OUTPUT_DIR, f"end_to_end_T{task_num}_S3.md")
    fill_template(s3_template, S3_PLACEHOLDER, s2_parsed['result'], s3_filled)

    # # === S3: 代码生成 ===
    # s3_output = os.path.join(OUTPUT_DIR, f"end_to_end_T{task_num}S3_{suffix}")
    # s3_branch = f"end_to_end_T{task_num}_S3"
    # s3_prompt = ("Please implement the feature based on the development document. "
    #              "Don't use make to build the project. "
    #              "Edit the files in the repository directly.")
    # # 代码生成可能需要更长时间
    # s3_parsed = run_stage(s3_filled, s3_output, s3_branch, model, s3_prompt, SKILL_S3, timeout=1800)
    # if not s3_parsed:
    #     logger.error(f"T{task_num} S3 failed")
    #     summary['stages']['S3'] = {'success': False}
    #     return summary
    # summary['stages']['S3'] = {
    #     'success': True,
    #     'output': s3_output,
    #     'filled_template': s3_filled,
    #     'cost': s3_parsed['total_cost_usd'],
    #     'duration_ms': s3_parsed['duration_ms']
    # }
    # logger.info(f"S3 done, cost={s3_parsed['total_cost_usd']}, duration_ms={s3_parsed['duration_ms']}")

    summary['success'] = True
    summary['total_cost'] = sum(s['cost'] for s in summary['stages'].values() if isinstance(s, dict) and 'cost' in s)
    summary['total_duration_ms'] = sum(s['duration_ms'] for s in summary['stages'].values() if isinstance(s, dict) and 'duration_ms' in s)
    logger.info(f"========== T{task_num} end_to_end done, total_cost={summary['total_cost']}, "
                f"total_duration_ms={summary['total_duration_ms']} ==========")

    # 保存任务摘要
    summary_file = os.path.join(OUTPUT_DIR, f"end_to_end_T{task_num}_summary_{suffix}.json")
    try:
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        logger.info(f"summary saved: {summary_file}")
    except Exception as e:
        logger.error(f"save summary failed: {e}")

    return summary


def run_end_to_end_test():
    """运行所有 end_to端 任务"""
    logger.info("======= start end_to_end test =======")
    logger.info(f"effort={config.effort}, use_think={config.use_think}, use_skills={config.use_skills}")
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    models = config.model
    tasks = get_end_to_end_tasks()
    if not tasks:
        logger.warning("no end_to_end tasks found")
        return

    for model in models:
        logger.info(f"------------ model {model} ------------")
        for task_num in tasks:
            run_end_to_end_pipeline(task_num, model)
            if config.rate_limiting:
                logger.info("rate limiting: sleep 60s")
                time.sleep(60)

    logger.info("======= end_to_end test finished =======")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DBC-Bench end-to-end pipeline (S1 -> S2 -> S3)")
    parser.add_argument("--task", type=str, help="specific task number, e.g. 1 (default: all)")
    parser.add_argument("--model", type=str, help="override model from config")
    parser.add_argument("--output-dir", type=str, default=OUTPUT_DIR, help="output directory")
    args = parser.parse_args()

    if args.output_dir:
        OUTPUT_DIR = args.output_dir
        os.makedirs(OUTPUT_DIR, exist_ok=True)

    if args.model:
        config.model = [args.model]

    if args.task:
        model = config.model[0] if config.model else "claude-opus-4-6"
        run_end_to_end_pipeline(args.task, model)
    else:
        run_end_to_end_test()
