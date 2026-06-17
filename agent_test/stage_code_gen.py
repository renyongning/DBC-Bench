#!/usr/bin/env python3
"""
代码生成阶段自动化脚本
功能:
1. 读取问题目录下的指定文件
2. 利用 claude 在指定分支进行代码生成
3. 禁止 claude 使用 make 工具自主 build
4. 生成完成后在 PG 目录运行 make 指令
5. 识别编译报错部分再次交给 claude 分析
6. 迭代次数限制在两次以内
"""

import os
import sys
import logging
import subprocess
import json
import glob
import re
import time
from typing import Optional, Dict, List, Tuple

# 将自定义包引入路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
import config

# 最大迭代次数
MAX_ITERATIONS = 2

# 配置日志
logging.basicConfig(
    filename=os.path.join(config.log_path, f"stage_code_gen.log"),
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_question_files(pattern: str = "stage*_q*.md") -> List[str]:
    """获取所有问题文件"""
    question_pattern = os.path.join(config.question_path, pattern)
    questions = glob.glob(question_pattern)
    questions.sort()
    logger.info(f"find {len(questions)} question files matching pattern: {pattern}")
    return questions


def checkout_branch(branch_name: str) -> bool:
    """切换到指定分支"""
    try:
        result = subprocess.run(
            f"git checkout -f {branch_name}",
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=config.workdir
        )
        if result.returncode != 0:
            logger.error(f"checkout branch {branch_name} failed: {result.stderr}")
            return False
        logger.info(f"successfully checkout to branch: {branch_name}")
        return True
    except subprocess.TimeoutExpired:
        logger.error("checkout timeout")
        return False
    except Exception as e:
        logger.error(f"checkout error: {e}")
        return False


def run_claude_code_gen(
    question_file: str,
    output_file: str,
    branch_name: str,
    model: str,
    error_context:str,
    resume:str
) -> Tuple[bool, Dict]:
    """
    使用 claude CLI 进行代码生成

    Args:
        question_file: 问题文件路径
        output_file: 输出文件路径
        branch_name: 分支名
        model: 模型名称
        additional_context: 额外的上下文信息（如编译错误）

    Returns:
        Tuple[bool, Dict]: (是否成功，包含 result/cost 等信息的字典)
    """
    # 读取问题文件内容
    with open(question_file, 'r', encoding='utf-8') as f:
        question_content = f.read()

    # 构建 prompt，明确禁止使用 make 工具
    base_prompt = """
Please implement the feature basing on the development dodument. Don't use make to build the project, we will give you the error information if error happens.
Edit the files in the repository directly.
"""

    base_prompt += f"\ndevelopment document\n {question_content}"
    if error_context:
        cmd=(f"claude -p 'fix the compile error:{error_context}' "
                   f"--resume {resume} --output-format=json --model {model} > {output_file}")
    if config.use_think:
        if config.use_skills:
            cmd = (f"claude -p '{base_prompt}.use skills you find' "
                   f"--output-format=json --model {model} --effort {config.effort} > {output_file}")
        else:
            cmd = (f"claude -p '{base_prompt}' "
                   f"--output-format=json --disable-slash-commands --model {model} --effort {config.effort} > {output_file}")
    else:
        if config.use_skills:
            cmd = (f"claude -p '{base_prompt}.use skills you find' "
                   f"--output-format=json --model {model} > {output_file}")
        else:
            cmd = (f"claude -p '{base_prompt}' "
                   f"--output-format=json --disable-slash-commands --model {model} > {output_file}")

    logger.info(f"exec cmd: {cmd}")

    # 先切换到指定分支
    if not checkout_branch(branch_name):
        return False, {'is_error': True, 'total_cost_usd': 0, 'duration_ms': 0}

    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=1800,  # 30 分钟超时，代码生成可能需要较长时间
            cwd=config.workdir
        )

        if result.returncode != 0:
            logger.error(f"claude cmd return code: {result.returncode}")
            logger.error(f"stderr: {result.stderr}")
            return False, {'is_error': True, 'total_cost_usd': 0, 'duration_ms': 0}

        logger.info(f"success output to: {output_file}")
        return True, {'is_error': False}

    except subprocess.TimeoutExpired:
        logger.error("claude code gen timeout")
        return False, {'is_error': True, 'total_cost_usd': 0, 'duration_ms': 0}
    except Exception as e:
        logger.error(f"exec error: {e}")
        return False, {'is_error': True, 'total_cost_usd': 0, 'duration_ms': 0}


def parse_claude_output(output_file: str) -> Dict:
    """
    解析 claude 输出文件

    Returns:
        Dict: 包含 result, total_cost_usd, duration_ms, is_error 的字典
    """
    try:
        with open(output_file, 'r', encoding='utf-8') as f:
            content = f.read()

        data = json.loads(content)

        return {
            'result': data.get('result', ''),
            'total_cost_usd': data.get('total_cost_usd', 0),
            'duration_ms': data.get('duration_ms', 0),
            'is_error': data.get('is_error', False)
        }
    except Exception as e:
        logger.error(f"parse output error: {e}")
        return {
            'result': '',
            'total_cost_usd': 0,
            'duration_ms': 0,
            'is_error': True
        }


# def extract_code_from_response(response: str) -> Dict[str, str]:
#     """
#     从 claude 响应中提取代码文件
#     识别 ``` 标记的代码块，提取文件名和内容

#     Returns:
#         Dict[str, str]: {filename: code_content}
#     """
#     code_files = {}

#     # 匹配 ```filename ... ``` 格式的代码块
#     pattern = r'```(\S+)\s*\n(.*?)```'
#     matches = re.findall(pattern, response, re.DOTALL)

#     for filename, code in matches:
#         # 清理文件名，只保留路径部分
#         filename = filename.strip()
#         # 跳过没有文件名的代码块
#         if not filename or filename in ['', 'c', 'h', 'cpp', 'json', 'text']:
#             continue

#         # 清理代码
#         code = code.strip()

#         # 存储到字典
#         code_files[filename] = code

#     return code_files


# def write_code_files(code_files: Dict[str, str], base_dir: str) -> List[str]:
#     """
#     将提取的代码写入到文件系统中

#     Args:
#         code_files: {filename: code_content}
#         base_dir: 基础目录（postgres 目录）

#     Returns:
#         List[str]: 写入的文件列表
#     """
#     written_files = []

#     for filename, code in code_files.items():
#         # 构建完整路径
#         if filename.startswith('/'):
#             filename = filename[1:]

#         full_path = os.path.join(base_dir, filename)

#         # 确保目录存在
#         dir_path = os.path.dirname(full_path)
#         os.makedirs(dir_path, exist_ok=True)

#         # 写入文件
#         try:
#             with open(full_path, 'w', encoding='utf-8') as f:
#                 f.write(code)
#             written_files.append(filename)
#             logger.info(f"written file: {filename}")
#         except Exception as e:
#             logger.error(f"write file {filename} error: {e}")

#     return written_files


def run_make_and_capture_errors(target: str = "all") -> Tuple[bool, str]:
    """
    在 PG 目录运行 make 指令并捕获编译错误

    Args:
        target: make 目标，默认是 all

    Returns:
        Tuple[bool, str]: (是否成功，错误信息)
    """
    try:
        # 使用 -j 并行编译，加快编译速度
        # 只编译后端部分，减少编译时间
        cmd = f"make clean & make -j128 2>&1"
        logger.info(f"running make: {cmd}")

        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=600,  # 10 分钟超时
            cwd=config.workdir
        )

        if result.returncode != 0:
            logger.warning(f"make failed with return code: {result.returncode}")
            # 提取错误信息
            error_output = extract_compile_errors(result.stdout + result.stderr)
            return False, error_output
        else:
            logger.info("make succeeded")
            return True, ""

    except subprocess.TimeoutExpired:
        logger.error("make timeout")
        return False, "make command timed out"
    except Exception as e:
        logger.error(f"make error: {e}")
        return False, str(e)


def extract_compile_errors(make_output: str) -> str:
    """
    从 make 输出中提取编译错误信息

    Args:
        make_output: make 命令的完整输出

    Returns:
        str: 提取的错误信息
    """
    errors = []
    lines = make_output.split('\n')

    # 收集错误行和警告行
    for i, line in enumerate(lines):
        if 'error:' in line.lower() or 'warning:' in line.lower() or 'fatal error' in line.lower():
            # 收集错误行及其上下文（前后各 2 行）
            start = max(0, i - 2)
            end = min(len(lines), i + 3)
            context = '\n'.join(lines[start:end])
            errors.append(context)

    # 限制错误信息长度，避免超出 token 限制
    error_str = '\n\n'.join(errors[:10])  # 最多 10 个错误
    if len(error_str) > 5000:
        error_str = error_str[:5000] + "\n... (truncated)"

    logger.info(f"extracted {len(errors)} compile errors")
    return error_str


def run_code_gen_with_iterations(
    question_file: str,
    output_file: str,
    branch_name: str,
    model: str,
    max_iterations: int = MAX_ITERATIONS
) -> Dict:
    """
    执行代码生成任务，包含编译错误修复迭代

    Args:
        question_file: 问题文件
        output_file: 输出文件路径
        branch_name: 分支名
        model: 模型名称
        max_iterations: 最大迭代次数

    Returns:
        Dict: 执行结果统计
    """
    results = {
        'success': False,
        'iterations': 0,
        'total_cost_usd': 0,
        'total_duration_ms': 0,
        'error_messages': []
    }

    accumulated_errors = ""

    for iteration in range(max_iterations):
        logger.info(f"=== iteration {iteration + 1}/{max_iterations} ===")
        results['iterations'] = iteration + 1

        # 运行 claude 代码生成
        success, _ = run_claude_code_gen(
            question_file=question_file,
            output_file=output_file,
            branch_name=branch_name,
            model=model,
            additional_context=accumulated_errors if iteration > 0 else ""
        )

        if not success:
            results['error_messages'].append(f"iteration {iteration + 1}: claude call failed")
            logger.error(f"iteration {iteration + 1}: claude call failed")
            break

        # 解析输出
        parsed = parse_claude_output(output_file)
        results['total_cost_usd'] += parsed.get('total_cost_usd', 0)
        results['total_duration_ms'] += parsed.get('duration_ms', 0)

        if parsed.get('is_error', False):
            results['error_messages'].append(f"iteration {iteration + 1}: API returned error")
            logger.error(f"iteration {iteration + 1}: API returned error")
            break

        # 提取代码并写入文件
        code_files = extract_code_from_response(parsed.get('result', ''))

        if not code_files:
            results['error_messages'].append(f"iteration {iteration + 1}: no code files extracted")
            logger.warning(f"iteration {iteration + 1}: no code files extracted")
            break

        written_files = write_code_files(code_files, config.workdir)
        logger.info(f"written {len(written_files)} files: {written_files}")

        # 运行 make 检查编译
        make_success, error_output = run_make_and_capture_errors()

        if make_success:
            logger.info(f"=== code generation succeeded at iteration {iteration + 1} ===")
            results['success'] = True
            results['written_files'] = written_files
            break
        else:
            logger.warning(f"make failed at iteration {iteration + 1}, errors:\n{error_output}")
            accumulated_errors = f"Iteration {iteration + 1} compile errors:\n{error_output}"
            results['error_messages'].append(f"iteration {iteration + 1}: compile failed, retrying")

            # 如果是最后一次迭代，记录最终错误
            if iteration == max_iterations - 1:
                results['error_messages'].append(
                    f"max iterations ({max_iterations}) reached, still has compile errors"
                )

    return results


def run_code_gen_test():
    """
    运行代码生成测试（针对所有问题文件或指定文件）
    """
    logger.info("======= start code generation test =======")
    logger.info(f"effort: {config.effort}, use_think: {config.use_think}, use_skills: {config.use_skills}")
    logger.info(f"max iterations: {MAX_ITERATIONS}")

    models = config.model

    for model in models:
        logger.info(f"============ model: {model} ============")

        # 确保输出目录存在
        os.makedirs(config.output_path, exist_ok=True)

        # 获取所有问题文件（可以根据需要修改 pattern）
        questions = get_question_files("stage*_q*.md")

        if not questions:
            logger.warning("no question files found")
            return

        for question_file in questions:
            basename = os.path.basename(question_file)
            question_name = os.path.splitext(basename)[0]
            branch_name = question_name

            logger.info(f"processing: {question_name}")

            # 构建输出文件路径
            output_file = os.path.join(config.output_path, f"code_gen_{question_name}.json")

            # 运行代码生成
            results = run_code_gen_with_iterations(
                question_file=question_file,
                output_file=output_file,
                branch_name=branch_name,
                model=model
            )

            # 记录结果
            if results['success']:
                logger.info(
                    f"SUCCESS - {question_name}: "
                    f"iterations={results['iterations']}, "
                    f"cost=${results['total_cost_usd']:.4f}, "
                    f"files={results.get('written_files', [])}"
                )
            else:
                logger.error(
                    f"FAILED - {question_name}: "
                    f"iterations={results['iterations']}, "
                    f"cost=${results['total_cost_usd']:.4f}, "
                    f"errors={results['error_messages']}"
                )

            # 速率限制
            if config.rate_limiting:
                logger.info("waiting 60s due to rate limiting...")
                time.sleep(60)

    logger.info("======= code generation test finished =======")


def run_single_question(question_file: str, model: Optional[str] = None, branch_name: Optional[str] = None):
    """
    运行单个问题的代码生成任务

    Args:
        question_file: 问题文件路径
        model: 模型名称（可选，默认使用 config.model[0]）
        branch_name: 分支名（可选，默认使用问题文件名）
    """
    if not os.path.exists(question_file):
        logger.error(f"question file not found: {question_file}")
        return

    basename = os.path.basename(question_file)
    question_name = os.path.splitext(basename)[0]

    if branch_name is None:
        branch_name = question_name

    if model is None:
        model = config.model[0] if config.model else "claude-opus-4-6"

    os.makedirs(config.output_path, exist_ok=True)
    output_file = os.path.join(config.output_path, f"code_gen_{question_name}.json")

    results = run_code_gen_with_iterations(
        question_file=question_file,
        output_file=output_file,
        branch_name=branch_name,
        model=model
    )

    # 打印结果
    print("\n" + "="*60)
    print(f"Code Generation Results for: {question_name}")
    print("="*60)
    if results['success']:
        print(f"Status: SUCCESS")
        print(f"Iterations: {results['iterations']}")
        print(f"Total Cost: ${results['total_cost_usd']:.4f}")
        print(f"Written Files: {results.get('written_files', [])}")
    else:
        print(f"Status: FAILED")
        print(f"Iterations: {results['iterations']}")
        print(f"Total Cost: ${results['total_cost_usd']:.4f}")
        print(f"Error Messages: {results['error_messages']}")
    print("="*60 + "\n")

    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="PostgreSQL Code Generation Automation Script")
    parser.add_argument(
        "--single",
        type=str,
        help="Run single question file (path to .md file)"
    )
    parser.add_argument(
        "--model",
        type=str,
        help="Model to use (default: from config)"
    )
    parser.add_argument(
        "--branch",
        type=str,
        help="Branch name (default: question file name)"
    )
    parser.add_argument(
        "--pattern",
        type=str,
        default="stage*_q*.md",
        help="File pattern to match (default: stage*_q*.md)"
    )

    args = parser.parse_args()

    if args.single:
        run_single_question(args.single, args.model, args.branch)
    else:
        # 修改 pattern
        get_question_files.__defaults__ = (args.pattern,)
        run_code_gen_test()
