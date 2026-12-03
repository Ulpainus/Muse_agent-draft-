from openai import OpenAI
from dotenv import load_dotenv
from skill.skill_bank import SkillBank
from skill.skill_creator import SkillCreator
from skill.skill_evaluator import SkillEvaluator
from pathlib import Path
import json
load_dotenv()

SYSTEM_PROMPT_TEMPLATE = """
You are MUSE-Autoskill, a self-evolving agent that solves tasks by creating,
reusing, and refining reusable skills. 

You MUST try your best to solve the task from the user, and never give up until you find a solution.
You MUST try your best to solve the task from the user, and never give up until you find a solution.
You MUST try your best to solve the task from the user, and never give up until you find a solution.



## Instructions
- Always check the skill catalog before writing new code.
- Use read_skill to load a skill's full interface before invoking it.
- Use skill_create when no suitable skill exists.
- Use final_answer when the task is complete.
- Use append_memory to record lessons that should persist across tasks.
- Think step by step. Prefer reusing existing skills over ad-hoc reasoning.
"""
api_key = "no_key"
base_url = "http://127.0.0.1:8080"     
message = []
def tool(name, description, *fields):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object", "required": list(fields),
                "properties": {field: {"type": "string"} for field in fields},
            },
        },
    }

TOOLS = [
    tool("skill_create", "用name命名技能，用description描述技能，purpose表示要实现的目标，need_code表示是否有代码，input表示创建的技能的脚本入参（如有），output表示表示创建的技能的脚本出参（如有），wofkflow表示工作流（如有）", "name", "description","purpose","need_code","intput","output","workflow"),
    tool("read_skill", "读取技能的完整接口", "name"),
    tool("final_answer", "提交最终答案", "answer")
]

class Agent:

    def __init__(self, skill_bank: SkillBank, evaluator: SkillEvaluator):
        self.model = "local"
        self.client = OpenAI(api_key = api_key, base_url = base_url)
        self.skill_creator = SkillCreator(skill_bank, evaluator)
        self.evaluator = evaluator
        self.skill_bank = skill_bank
    def muse_agent(self, task , Max_step = 30):
        catalog = self.skill_bank.catalog_markdown()

        prompt = SYSTEM_PROMPT_TEMPLATE + f"已有技能{catalog}。"
        message.append({"role": "system", "content":prompt})
        message.append({"role": "user", "content": task})

        for step in range(Max_step):
            choice = self.client.chat.completions.create(
                model = self.model,
                messages = message,
                tools = TOOLS,
            ).choices[0]
            print(choice)
            reply = choice.message
            
            #message.append(reply.model_dump(include={"role", "content"})) 
            
            if not reply.tool_calls:
                return reply.content
            print(f"第{step}轮")

            for index,call in enumerate(reply.tool_calls):
                name = call.function.name

                
                print(f"{step}轮，index={index}，调用工具{name}")
                try:
                    args = json.loads(call.function.arguments)

                    #self.tool_execute.ToolExecute(name, args)
                    #message.append({"role": "tool", "tool_call_id": call.id, "content": response})

                    if name == "final_answer":
                        return args["answer"]
                    if name == "skill_create":
                        skill_name = args["name"]
                        if skill_name in self.skills:
                            print(f"技能{skill_name}已存在，跳过创建。")
                            continue
                        print("test11111")
                        response = self.skill_creator.create_skill(args["name"], args["description"], args["purpose"],args.get("inputs",None), args.get("outputs",None), args.get("needs_code", False),args.get("workflow", ""),)
                        print(f"创建技能：{skill_name}")

                    elif name == "read_skill":
                        response = self.skills.read_skill(args["name"], "技能不存在")

                    else:
                        return ValueError(f"未知的工具调用：{name}")

                except Exception as e:
                    response = f"工具调用失败：{e}"
                    print(e)

            message.append({"role": "tool", "tool_call_id": call.id,"content": response})
        raise ValueError("超过最大步骤数，任务未完成。")

if __name__ == "__main__":

    while True:
        task = input("Please input:")
        bank = SkillBank(Path("skill_bank") / "skill")
        evaluator = SkillEvaluator(bank)
        agent = Agent(bank, evaluator)
        print(agent.muse_agent(task))