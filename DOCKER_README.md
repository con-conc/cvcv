# Docker 기반 진동대 마커 추적 시스템

이 문서는 Docker를 사용한 진동대 마커 추적 시스템의 컨테이너화, 버전 관리, 배포에 대한 완전한 가이드입니다.

## 🐳 Docker 아키텍처

### 멀티 스테이지 빌드

```
base (시스템 의존성)
├── development (개발 환경)
├── production (운영 환경)
└── jupyter (분석 환경)
```

### 서비스 구성

- **vibration-tracker**: 메인 애플리케이션
- **postgres**: 추적 데이터 저장소
- **redis**: 세션 및 캐시 관리
- **jupyter**: 데이터 분석 노트북
- **nginx**: 파일 서버 및 프록시
- **prometheus/grafana**: 모니터링 스택
- **xvfb**: GUI 지원을 위한 가상 디스플레이

## 🚀 빠른 시작

### 1. 개발 환경 실행

```bash
# 이미지 빌드
./scripts/build.sh

# 개발 환경 시작
docker-compose -f docker-compose.dev.yml up

# 또는 백그라운드에서 실행
docker-compose -f docker-compose.dev.yml up -d
```

**접속 정보:**
- 🚀 메인 앱: http://localhost:5000
- 📓 Jupyter Lab: http://localhost:8888 (토큰: dev123)
- 🗄️ PostgreSQL: localhost:5433
- 💾 Redis: localhost:6380
- 📦 MinIO: http://localhost:9001 (minioadmin/minioadmin123)

### 2. 운영 환경 배포

```bash
# 자동 배포 스크립트 사용
./scripts/deploy.sh v1.0.0 production

# 또는 수동 실행
docker-compose -f docker-compose.prod.yml up -d
```

**접속 정보:**
- 🌐 애플리케이션: http://localhost
- 📊 Grafana: http://localhost:3000
- 📈 Prometheus: http://localhost:9090
- 📁 파일 서버: http://localhost:8080

## 📦 버전 관리

### 버전 관리 도구 사용

```bash
# 현재 버전 확인
./scripts/version-manager.sh current

# 버전 목록 보기
./scripts/version-manager.sh list

# 버전 업데이트 (patch, minor, major)
./scripts/version-manager.sh bump minor

# 특정 버전으로 태그
./scripts/version-manager.sh tag v1.2.3

# 레지스트리에 푸시
./scripts/version-manager.sh push v1.2.3

# 완전한 릴리스 (빌드 + 태그 + 푸시)
./scripts/version-manager.sh release v1.2.3
```

### 버전 롤백

```bash
# 이전 버전으로 롤백
./scripts/version-manager.sh rollback v1.1.0

# 롤백 후 서비스 재시작
docker-compose -f docker-compose.prod.yml up -d --no-deps vibration-tracker
```

## 🔧 환경별 설정

### 개발 환경 (Development)

**특징:**
- 핫 리로드 지원
- 디버그 모드 활성화
- 개발용 데이터베이스 분리
- Jupyter Lab 포함
- MinIO 로컬 스토리지

**환경 변수:** `docker/dev.env`

### 운영 환경 (Production)

**특징:**
- 최적화된 이미지 크기
- 보안 강화 (secrets 사용)
- 자동 백업 시스템
- 모니터링 스택
- 로드 밸런싱 준비

**환경 변수:** `docker/prod.env`

## 🛡️ 보안 설정

### Secrets 관리

```bash
# 운영 환경용 비밀번호 생성
mkdir -p secrets
openssl rand -base64 32 > secrets/db_password.txt
openssl rand -base64 16 > secrets/grafana_password.txt
chmod 600 secrets/*.txt
```

### SSL/TLS 설정 (운영 환경)

```bash
# SSL 인증서 디렉토리 생성
mkdir -p /var/lib/vibration-tracker/ssl

# Let's Encrypt 인증서 사용 예시
certbot certonly --standalone -d your-domain.com
cp /etc/letsencrypt/live/your-domain.com/* /var/lib/vibration-tracker/ssl/
```

## 📊 모니터링 및 로깅

### Prometheus 메트릭

- **시스템 메트릭**: CPU, 메모리, 디스크 사용량
- **애플리케이션 메트릭**: 추적 성능, 처리 시간
- **데이터베이스 메트릭**: 연결 수, 쿼리 성능

### Grafana 대시보드

사전 구성된 대시보드:
- 시스템 리소스 모니터링
- 애플리케이션 성능 추적
- 데이터베이스 상태 모니터링

### 로그 관리

```bash
# 전체 서비스 로그 보기
docker-compose -f docker-compose.prod.yml logs -f

# 특정 서비스 로그
docker-compose -f docker-compose.prod.yml logs -f vibration-tracker

# 로그 크기 제한 (운영 환경)
docker-compose -f docker-compose.prod.yml config --services | \
    xargs -I {} docker-compose -f docker-compose.prod.yml logs --tail=100 {}
```

## 🔄 백업 및 복구

### 데이터베이스 백업

```bash
# 수동 백업
docker-compose -f docker-compose.prod.yml exec postgres \
    pg_dump -U tracker_user vibration_tracking > backup_$(date +%Y%m%d_%H%M%S).sql

# 자동 백업 (cron 설정)
0 2 * * * /path/to/project/scripts/backup.sh
```

### 데이터 복구

```bash
# 데이터베이스 복구
docker-compose -f docker-compose.prod.yml exec -T postgres \
    psql -U tracker_user -d vibration_tracking < backup_file.sql

# 볼륨 백업
docker run --rm -v prod_postgres_data:/data -v $(pwd):/backup \
    alpine tar czf /backup/postgres_backup.tar.gz -C /data .
```

## 🔧 개발 워크플로우

### 1. 개발 환경 설정

```bash
# 프로젝트 클론
git clone <repository-url>
cd vibration-tracker

# 개발 환경 시작
docker-compose -f docker-compose.dev.yml up -d

# 개발 컨테이너 접속
docker-compose -f docker-compose.dev.yml exec vibration-tracker-dev bash
```

### 2. 코드 변경 및 테스트

```bash
# 코드 변경 후 컨테이너 재시작 (핫 리로드)
docker-compose -f docker-compose.dev.yml restart vibration-tracker-dev

# 테스트 실행
docker-compose -f docker-compose.dev.yml exec vibration-tracker-dev \
    python -m pytest tests/
```

### 3. 버전 릴리스

```bash
# 코드 변경 완료 후
git add .
git commit -m "feat: 새로운 기능 추가"

# 버전 업데이트
./scripts/version-manager.sh bump minor

# 릴리스 생성
./scripts/version-manager.sh release $(cat VERSION)
```

## 🐛 트러블슈팅

### 일반적인 문제들

1. **GUI 실행 안됨**
   ```bash
   # X11 포워딩 설정 확인
   xhost +local:docker
   export DISPLAY=:0
   ```

2. **권한 문제**
   ```bash
   # 컨테이너 내 파일 권한 수정
   docker-compose exec vibration-tracker chown -R appuser:appuser /app
   ```

3. **메모리 부족**
   ```bash
   # Docker 메모리 제한 늘리기
   docker system prune -f
   docker-compose down
   docker-compose up -d
   ```

### 성능 최적화

1. **이미지 크기 최적화**
   ```bash
   # 멀티 스테이지 빌드 사용 (이미 구현됨)
   # 불필요한 패키지 제거
   # .dockerignore 활용
   ```

2. **볼륨 성능**
   ```bash
   # SSD 사용 권장
   # 볼륨 마운트 최적화
   # 캐시 활용
   ```

## 📚 유용한 명령어 모음

### Docker 관리

```bash
# 모든 컨테이너 중지
docker stop $(docker ps -q)

# 사용하지 않는 리소스 정리
docker system prune -a

# 이미지 크기 확인
docker images --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}"

# 컨테이너 리소스 사용량
docker stats
```

### 로그 및 디버깅

```bash
# 실시간 로그 스트림
docker-compose logs -f --tail=100

# 컨테이너 내부 접속
docker-compose exec <service-name> bash

# 네트워크 연결 확인
docker-compose exec vibration-tracker ping postgres
```

### 데이터 관리

```bash
# 볼륨 목록
docker volume ls

# 볼륨 상세 정보
docker volume inspect <volume-name>

# 데이터 백업
docker run --rm -v <volume-name>:/data -v $(pwd):/backup alpine \
    tar czf /backup/backup.tar.gz -C /data .
```

## 🔮 고급 기능

### 1. 클러스터 배포 (Docker Swarm)

```bash
# Swarm 초기화
docker swarm init

# 스택 배포
docker stack deploy -c docker-compose.prod.yml vibration-tracker

# 서비스 스케일링
docker service scale vibration-tracker_vibration-tracker=3
```

### 2. CI/CD 파이프라인

GitHub Actions 예시:
```yaml
name: Build and Deploy
on:
  push:
    tags: ['v*']
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Build and Push
        run: |
          ./scripts/build.sh ${{ github.ref_name }}
          ./scripts/version-manager.sh push ${{ github.ref_name }}
```

### 3. 멀티 아키텍처 빌드

```bash
# ARM64 및 AMD64 지원
docker buildx create --use
docker buildx build --platform linux/amd64,linux/arm64 \
    -t vibration-tracker:multiarch .
```

## 📞 지원 및 문의

- **이슈 리포팅**: GitHub Issues
- **문서**: 프로젝트 Wiki
- **개발팀**: development@your-company.com

---

**Happy Dockerizing! 🐳**