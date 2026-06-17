import os
import sys
import logging
import subprocess
import json
import glob
import re
# 将自定义包引入路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
import config
test_number=2
# 配置日志
logging.basicConfig(
    filename=os.path.join(config.log_path, f"stage2log"),
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_stage2_questions():
    """获取所有 stage2 问题文件"""
    question_pattern = os.path.join(config.question_path, "stage2_q*.md")
    questions = glob.glob(question_pattern)
    questions.sort()  # 按文件名排序
    logger.info(f"find {len(questions)} stage2 question files")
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
    prompt = "return the functions and strucs you need to change or add in json mode. For easilier test, the json struct should start with <json> and end with </json>"
    if(config.use_think):
        if(config.use_skills):
            cmd = f"cat {question_file} | claude -p 'use skill pg_architecture_design. {prompt}' --output-format=json --model {model} --effort {config.effort}> {output_file}"
        else:
            cmd=f"cat {question_file} | claude -p '{prompt}' --output-format=json --disable-slash-commands --model {model} --effort {config.effort}> {output_file}"
    else:
        if(config.use_skills):
            cmd = f"cat {question_file} | claude -p 'use skill pg_architecture_design. {prompt}' --output-format=json --model {model} > {output_file}"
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
            timeout=600,  # 5 分钟超时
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
        dict: {result:json 文件的 result 中的json内容,"total_cost_usd":"total_cost_usd"属性}
    """
    try:
        with open(output_file, 'r') as f:
            content = f.read()

        data = json.loads(content)
        origin_result = data.get('result', '')

        # 提取 <json> 和 </json> 之间的内容
        json_match = re.search(r'<json>\s*(.*?)\s*</json>', origin_result, re.DOTALL)

        if json_match:
            json_content = json_match.group(1)
            try:
                parsed_result = json.loads(json_content)
                print(parsed_result)
            except json.JSONDecodeError as e:
                logger.error(f"解析 <json> 标签内的 JSON 失败：{e}")
                return 
                {
                    'result': None,
                    'total_cost_usd': 0,
                    'duration_ms': 0,
                    'is_error': True
                }
        else:
            logger.warning("未找到 <json></json> 标签")
            parsed_result=None

        return {
            'result': parsed_result,
            'total_cost_usd': data.get('total_cost_usd', 0),
            'duration_ms': data.get('duration_ms', 0),
            'is_error': data.get('is_error', False)
        }
    except Exception as e:
        logger.error(f"解析输出文件失败：{e}")
        return {
            'result': None,
            'total_cost_usd': 0,
            'duration_ms': 0,
            'is_error': True
        }
def find_match(standard_ans,LLM_changelist):
    if "location" in standard_ans:
        for LLM_adds in LLM_changelist:
            if((LLM_adds["name"] in standard_ans["name"]) and (LLM_adds["location"] in standard_ans["location"])):
                return True
    else:
        for LLM_adds in LLM_changelist:
            if(standard_ans["name"]==LLM_adds["name"]):
                return True
    return False
def get_score(output_file,standard_file):
    """
    结果文件路径
    标准答案文件路径
    """
    results={}
    add_accuracy=0
    change_accuracy=0
    accuracy=0
    LLM_output=parse_output(output_file)
    if LLM_output["result"]:
        LLM_ans=LLM_output["result"]
    else:
        LLM_ans=None
    try:
        with open(standard_file, 'r') as f:
                content = f.read()
        standard_ans=json.loads(content)
        new_definition_number=standard_ans.get('new_definition_number',0)
        change_definition_number=standard_ans.get('change_definiton_number',0)
        new_definition_list=standard_ans.get('new_definition',[])
        change_definition_list=standard_ans.get('change_definition',[])
        if LLM_ans:
            
            LLM_add_list=LLM_ans.get('new_definition',[])
            LLM_change_list=LLM_ans.get('change_definition',[])
            for new_definition in new_definition_list:
                if(find_match(new_definition,LLM_add_list)):
                    add_accuracy+=1
            for change in change_definition_list:
                if(find_match(change,LLM_change_list)):
                    change_accuracy+=1
            accuracy=(add_accuracy+change_accuracy)/(new_definition_number+change_definition_number)
            results = {
                        'success': True,
                        'add_accuracy':add_accuracy,
                        'change_accuracy':change_accuracy,
                        'accuracy':accuracy,
                        'cost': LLM_output['total_cost_usd'],
                        'duration_ms':LLM_output['duration_ms']
                    }
            logger.info(f"accuracy: {accuracy:.2%}, cost: {LLM_output['total_cost_usd']}, duration_ms:{LLM_output['duration_ms']}")
        else:
            logger.warning(f"输出格式错误")
            results={
                'success': False,
                'error': 'API return error',
                'add_accuracy':0,
                'change_accuracy':0,
                'accuracy':0,
                'cost': 0,
                'duration_ms':0
            }

        return results
    except Exception as e:
        logger.error(f"分数计算失败：{e}")
        return results

def run_stage2_test():
    """
    运行 stage2 所有测试
    """
    logger.info("----------start stage2---------")
    models=config.model
    for model in models:
        logger.info(f"Effort:{config.effort}-------use_skills:{config.use_skills}------------ model {model}----------")
        # 确保输出目录存在
        os.makedirs(config.output_path, exist_ok=True)

        # 获取所有问题文件
        questions = get_stage2_questions()

        if not questions:
            logger.warning("can not find stage2 question")
            return
        for question_file in questions:
            avg_accuracy=0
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
            standard_file = os.path.join(config.ans_path, f"ans_{question_name}.json")

            # 运行测试
            for i in range(0,test_number):
                if (config.has_ans):
                    success=True
                else:
                    success = run_claude_test(question_file, output_file,branchname,model)

                if success:
                    result=get_score(output_file,standard_file)
                    avg_accuracy+=result['accuracy']
                    avg_cost+=result["cost"]
                    avg_time+=result["duration_ms"]
                else:
                    logger.error(f"Command execution failed")
                    break
            avg_accuracy/=test_number
            avg_time/=test_number
            avg_cost/=test_number
            logger.info(f"'accuracy':{avg_accuracy:.2%}, avg_cost: {avg_cost}, duration_ms:{avg_time}")
    logger.info("-----stage test end-------")

if __name__ == "__main__":
    run_stage2_test()