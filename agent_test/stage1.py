import os
import sys
import logging
import subprocess
import json
import glob
import re
import time
# 将自定义包引入路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
import config
test_number=3
# 配置日志
logging.basicConfig(
    filename=os.path.join(config.log_path, f"stage1log"),
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_stage1_questions():
    """获取所有 stage1 问题文件"""
    question_pattern = os.path.join(config.question_path, "stage1_q*.md")
    questions = glob.glob(question_pattern)
    questions.sort()  # 按文件名排序
    logger.info(f"find {len(questions)} stage1 question files")
    return questions


def run_claude_test(question_file, output_file,branchname,model):
    """
    使用 claude CLI 运行测试

    Args:
        question_file: 问题文件路径
        output_file: 输出文件路径
        branchname:分支名
    Returns:
        bool: 是否成功执行
    """
    prompt = "give me the files you need to modify"
    if(config.use_think):
        if(config.use_skills):
            cmd = f"cat {question_file} | claude -p 'use skills pg_demand_understand. {prompt}' --output-format=json --model {model} --effort {config.effort}> {output_file}"
        else:
            cmd=f"cat {question_file} | claude -p '{prompt}' --output-format=json --disable-slash-commands --model {model} --effort {config.effort}> {output_file}"
    else:
        cmd=f"cat {question_file} | claude -p '{prompt}' --output-format=json --disable-slash-commands --model {model} > {output_file}"
    logger.info(f"exec:{cmd}")

    try:
        result=subprocess.run(
           f"git checkout {branchname}",
           shell=True,
           capture_output=True,
           text=True,
           timeout=300,  # 5 分钟超时
           cwd=config.workdir
        )
        if result.returncode != 0:
            logger.error(f"error return: {result.returncode}")
            logger.error(f"stderr: {result.stderr}")
            return False
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=300,  # 5 分钟超时
            cwd=config.workdir
        )

        if result.returncode != 0:
            logger.error(f"error return: {result.returncode}")
            logger.error(f"stderr: {result.stderr}")
            return False

        logger.info(f"success output to: {output_file}")
        return True

    except subprocess.TimeoutExpired:
        logger.error(f"time out")
        return False
    except Exception as e:
        logger.error(f"exec error: {e}")
        return False


def parse_output(output_file):
    """
    解析输出文件，获取返回结果以及总花费，并根据 json 文件中的"is_error"属性判断是否成功

    Args:
        output_file: 输出文件路径

    Returns:
        dict: {result:json 文件的 result 属性，"total_cost_usd":"total_cost_usd"属性}
    """
    try:
        with open(output_file, 'r') as f:
            content = f.read()

        data = json.loads(content)

        return {
            'result': data.get('result', ''),
            'total_cost_usd': data.get('total_cost_usd', 0),
            'duration_ms':data.get('duration_ms',0),
            'is_error': data.get('is_error', False)
        }
    except Exception as e:
        logger.error(f"解析输出文件失败：{e}")
        return {
            'result': '',
            'total_cost_usd': 0,
            'duration_ms':0,
            'is_error': True
        }

def get_score(output_file,standard_file):
    """
    结果文件路径
    标准答案文件路径
    """
    results = {}
    parsed = parse_output(output_file)
    if not parsed['is_error']:
        # 获取 AI 返回的文件列表
        ai_files = set(re.findall(r'\b(src/[^\s]+)', parsed['result']))
        # 读取标准答案
        standard_files = set()
        if os.path.exists(standard_file):
            with open(standard_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        standard_files.add(line)
        # 计算准确率（TP / (TP + FP + FN)）
        if standard_files:
            tp = len(ai_files & standard_files)  # 正确预测
            fp = len(ai_files - standard_files)  # 误报
            fn = len(standard_files - ai_files)  # 漏报

            if tp + fp + fn > 0:
                accuracy = tp / (tp+fn)
                recall=tp/(tp+fp)
            else:
                accuracy = 0
                recall=0

            results = {
                    'success': True,
                    'output_file': output_file,
                    'ai_files': list(ai_files),
                    'standard_files': list(standard_files),
                    'accuracy': accuracy,
                    'recall':recall,
                    'cost': parsed['total_cost_usd'],
                    'duration_ms':parsed['duration_ms']
                }
            logger.info(f"accuracy: {accuracy:.2%},'recall':{recall:.2%}, cost: {parsed['total_cost_usd']}, duration_ms:{parsed['duration_ms']}")
    else:
        results = {
            'success': False,
            'error': 'API returned error',
            'cost': parsed['total_cost_usd'],
            'duration_ms':parsed['duration_ms']
        }
        logger.warning(f"API returned error")
    return results
def run_stage1_test():
    """
    运行 stage1 所有测试
    """
    models=config.model
    logger.info("-------start stage1-------")
    logger.info(f"Effort level:{config.effort}-----Use think prompt:{config.use_think}----use skills:{config.use_skills}")
    for model in models:
        logger.info(f"------------ model {model}----------")
        # 确保输出目录存在
        os.makedirs(config.output_path, exist_ok=True)

        # 获取所有问题文件
        questions = get_stage1_questions()
        
        if not questions:
            logger.warning("can not find stage1 question")
            return
        for question_file in questions:
            avg_accuracy=0
            avg_recall=0
            avg_cost=0
            avg_time=0
            # 提取问题编号
            basename = os.path.basename(question_file)
            question_name = os.path.splitext(basename)[0]  # 去掉.md 后缀
            branchname=question_name
            logger.info(f"question: {question_name}")

            # 构建输出文件路径
            output_file = os.path.join(config.output_path, f"ans_{question_name}")
            # 标准答案路径
            standard_file = os.path.join(config.ans_path, f"ans_{question_name}")

            # 运行测试
            for i in range(0,test_number):
                if (config.has_ans):
                    success=True
                else:
                    success = run_claude_test(question_file, output_file,branchname,model)

                if success:
                    result=get_score(output_file,standard_file)
                    avg_accuracy+=result["accuracy"]
                    avg_recall+=result["recall"]
                    avg_cost+=result["cost"]
                    avg_time+=result["duration_ms"]
                else:
                    logger.error(f"Command execution failed in {question_name}, model {model} ")
                    break
                if(config.rate_limiting):
                    time.sleep(60)
            avg_accuracy=avg_accuracy/test_number
            avg_recall=avg_recall/test_number
            avg_cost=avg_cost/test_number
            avg_time=avg_time/test_number
            logger.info(f"avg_accuracy: {avg_accuracy:.2%},'avg_recall':{avg_recall:.2%}, avg_cost: {avg_cost}, duration_ms:{avg_time}")
    logger.info("-----stage test end-------")


if __name__ == "__main__":
    run_stage1_test()