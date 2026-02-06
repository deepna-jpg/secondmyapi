# api_server.py
import os
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from google import genai
from fastmcp import Client
import uvicorn

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

# 1. 환경 설정
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MCP_SERVER_URL = "http://localhost:8002/sse"  # Fashion Server 주소

# 2. FastAPI 앱 생성
app = FastAPI(title="AI Stylist API")

# CORS 설정 (React 연동 필수)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 시스템 프롬프트 (agent.py와 동일)
SYSTEM_INSTRUCTION = """
당신은 패션 어시스턴트입니다. 사용자의 질문에 답하기 위해 반드시 제공된 도구(tools)를 사용해야 합니다.
절대 추측하지 말고, 반드시 도구를 호출해서 정보를 얻은 후 답변하세요.
"""

# 3. 요청 데이터 구조 정의
class ChatRequest(BaseModel):
    query: str  # 예: "ideabong 오늘 뭐 입어?"

# 4. Gemini 클라이언트 생성 (전역으로 한 번만)
gemini_client = genai.Client(api_key=GEMINI_API_KEY)

# 5. 서버 시작 시 도구 목록 출력
@app.on_event("startup")
async def startup_event():
    logger.info("📡 MCP 서버에 연결하여 도구 목록 확인 중...")
    try:
        mcp_client = Client(MCP_SERVER_URL)
        async with mcp_client:
            tools_list = await mcp_client.list_tools()
            logger.info(f"📦 사용 가능한 도구 ({len(tools_list)}개):")
            for tool in tools_list:
                logger.info(f"   📌 {tool.name}")
                logger.info(f"      설명: {tool.description}")
                if hasattr(tool, 'inputSchema') and tool.inputSchema:
                    params = tool.inputSchema.get('properties', {})
                    if params:
                        logger.info(f"      파라미터: {list(params.keys())}")
    except Exception as e:
        logger.warning(f"⚠️ MCP 서버 연결 실패: {e}")

# 6. API 엔드포인트 생성
@app.post("/chat")
async def chat_endpoint(request: ChatRequest):
    """
    React에서 질문을 받아 Gemini Agent를 실행하고 결과를 반환합니다.
    """
    logger.info(f"📨 요청 받음: {request.query}")

    try:
        # (1) MCP 클라이언트 연결
        mcp_client = Client(MCP_SERVER_URL)

        # (2) 에이전트 실행 로직
        async with mcp_client:
            logger.info("✅ MCP 서버 연결 성공")

            # MCP 세션 가져오기
            session = mcp_client.session
            logger.info(f"🔧 MCP 세션 타입: {type(session).__name__}")

            # ⭐ 핵심: mcp_client.session을 tools에 전달
            response = await gemini_client.aio.models.generate_content(
                model="gemini-2.0-flash", 
                contents=request.query,
                config=genai.types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0,
                    tools=[session],  # ⭐ 핵심: MCP 세션 주입
                ),
            )

            logger.info(f"✅ 응답 생성 완료")
            logger.info(f"📊 응답 텍스트 길이: {len(response.text) if response.text else 0}")

            # (3) 결과 반환
            return {"response": response.text}

    except Exception as e:
        logger.error(f"❌ 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health_check():
    """서버 상태 확인용"""
    return {"status": "ok", "mcp_server": MCP_SERVER_URL}

if __name__ == "__main__":
    logger.info("🚀 AI Stylist API 서버 시작 (포트: 8004)")
    uvicorn.run(app, host="0.0.0.0", port=8004)