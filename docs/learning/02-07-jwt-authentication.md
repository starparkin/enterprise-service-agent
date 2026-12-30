# Phase 2-7：用户认证 JWT

> **教学时间**：2026-12-28  
> **对应源码**：`backend/app/core/security.py`、`app/api/auth.py`、`app/api/deps.py`

---

## 一、功能需求分析

### 做什么？

实现用户注册 → 登录 → Token 签发 → 访问受保护接口的完整认证流程。

### 为什么需要？

HTTP 协议是**无状态**的：每次请求都是独立的，服务器记不住"刚才那个人是谁"。

```
请求 1：GET /api/v1/auth/me → 服务器："你是谁？我不知道。"
请求 2：GET /api/v1/auth/me → 服务器："你是谁？我还是不知道。"
```

JWT 解决这个问题：

```
① 用户登录 → 服务器返回一个签名的 token（里面写了"user_id=123, role=customer"）
② 以后每个请求都带这个 token（Authorization: Bearer xxx）
③ 服务器解密 token → "哦，你是 user_id=123，免密使用"
```

---

## 二、核心技术讲解

### 2.1 密码怎么存？—— bcrypt 哈希

**绝对不能存明文密码！** 数据库泄露 = 用户裸奔。

```python
# security.py
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)  # "123456" → "$2b$12$..."

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)
```

`bcrypt` 的厉害之处：
- **同样的密码，hash 出来次次不一样**（内部自动加随机 salt）
- **不可逆**：hash → 明文计算上不可能，即使数据库泄露也解不出密码
- **故意慢**：内部迭代很多次，暴力破解一个密码要很久

登录验证时：`verify_password("用户输入的密码", "数据库存的hash")` → bcrypt 用相同的算法计算一遍 → 比对结果。

### 2.2 JWT 结构

JWT 是三个 Base64 字符串拼在一起，用 `.` 隔开：

```
Header          Payload             Signature
eyJhbGc...      eyJzdWIiOi...       SflKxwR...
```

| 部分 | 内容 | 作用 |
|------|------|------|
| **Header** | `{"alg": "HS256"}` | 告诉你怎么验证签名 |
| **Payload** | `{"sub": "user_id", "username": "张三", "role": "customer", "exp": 1735689600}` | 实际数据（不加密，只是 Base64 编码） |
| **Signature** | `HMAC-SHA256(Header + "." + Payload, JWT_SECRET_KEY)` | 防篡改：任何人改了 Payload，签名就对不上了 |

**"不加密"是什么意思？** 任何人拿到 token 都能解码看 Payload（用 jwt.io 就可以）。**所以不要在 Payload 里放密码、银行卡号等敏感信息**。JWT 的作用不是加密，是**防止篡改**——你想把 `role: customer` 改成 `role: admin`？Signature 就对不上了，服务器拒绝。

### 2.3 Access Token vs Refresh Token

| | Access Token | Refresh Token |
|---|---|---|
| **有效期** | 短（15-30 分钟） | 长（7-30 天） |
| **用途** | 访问 API | 换取新的 Access Token |
| **存在哪** | 前端内存 | httpOnly Cookie 或安全存储 |

**为什么要有两个？**

如果只有一个长期 token：
- token 泄露 → 坏人可以用一个月
- 想踢掉坏人 → 只有一个 token，踢不掉

分裂成两个：
- Access Token 15 分钟过期 → 泄露了也只危险 15 分钟
- Access Token 过期 → 用 Refresh Token 换新的，不用重新登录
- 想踢掉坏人 → 把 Refresh Token 拉黑，下次换不了 Access Token 就失效了

### 2.4 双 Token 流程

```
① 登录（用户名 + 密码）
   → 返回 access_token (15分钟) + refresh_token (7天)

② 访问 API（Authorization: Bearer access_token）
   → 服务器验证 access_token → 返回数据

③ access_token 过期
   → 客户端发 refresh_token → 服务器返回新的 access_token
   → 不用重新登录

④ refresh_token 也过期
   → 重新登录（用户名 + 密码）
```

### 2.5 依赖注入（Depends）

```python
# deps.py
async def get_current_user(
    authorization: str = Header(...),  # 从请求头拿 token
    db=Depends(get_db),
) -> User:
    token = authorization.removeprefix("Bearer ")
    payload = decode_token(token)          # 解码 JWT
    user_id = payload.get("sub")           # 拿到 user_id
    user = await db.get(User, user_id)     # 查数据库
    return user                            # 返回 User 对象
```

在路由里使用：

```python
@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    # FastAPI 自动调用 get_current_user，拿到 user 对象
    return {"data": user}
```

**这就是 FastAPI 的"依赖注入"**：`Depends(get_current_user)` 告诉 FastAPI"调用这个路由之前，先跑 `get_current_user` 函数，把返回值传进来"。

---

## 三、代码结构

```
backend/app/
├── core/
│   └── security.py          # bcrypt 密码哈希 + JWT 编解码
├── api/
│   ├── deps.py              # 依赖注入（get_db, get_current_user）
│   └── auth.py              # 注册 / 登录 / 刷新 / 个人信息 四个接口
```

---

## 四、代码逐段讲解

### `security.py` — 密码

```python
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)  # 明文 → bcrypt hash

def verify_password(plain_password, hashed_password) -> bool:
    return pwd_context.verify(plain_password, hashed_password)  # 比对
```

### `security.py` — JWT

```python
def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm="HS256")
```

关键参数：
- `exp`：过期时间（UNIX 时间戳），JWT 库自动校验
- `type`：`"access"` vs `"refresh"`，防止拿 Refresh Token 当 Access Token 用

### `auth.py` — 注册

```python
@router.post("/register", status_code=201)
async def register(body: RegisterRequest, db=Depends(get_db)):
    # ① 检查用户名唯一 + 邮箱唯一
    # ② 密码做 bcrypt 哈希（不存明文！）
    # ③ 创建 User，写入数据库
    # ④ 返回用户信息（不返回密码）
```

### `auth.py` — 登录

```python
@router.post("/login")
async def login(body: LoginRequest, db=Depends(get_db)):
    # ① 查用户（username）
    # ② 验密码（hash_password vs 数据库 hashed_password）
    # ③ 检查 is_active（停用用户禁止登录）
    # ④ 生成双 token
    # ⑤ 更新 last_login_at
```

### `deps.py` — 获取当前用户

```python
async def get_current_user(
    authorization: str = Header(...),  # "Bearer xxx"
    db=Depends(get_db),
) -> User:
    token = authorization.removeprefix("Bearer ")
    payload = decode_token(token)         # ① 解码 JWT（自动验签 + 验过期）
    user_id = payload.get("sub")          # ② 拿到 user_id
    user = await db.get(User, user_id)    # ③ 查数据库
    return user                           # ④ 返回 User 对象
```

**注意**：即使 JWT 有效，也要查数据库——用户可能在签发 token 后被停用。

---

## 五、知识点总结

### 必须掌握
- [ ] bcrypt 哈希：不可逆、自动加 salt、故意慢（防暴力破解）
- [ ] JWT 三部分：Header / Payload / Signature
- [ ] JWT 不加密（Payload 任何人可读），用途是防篡改
- [ ] 双 Token：Access（短）+ Refresh（长）
- [ ] `Depends(get_current_user)` 依赖注入：自动验证 token 并返回 User

### 面试可能问

**Q**：JWT 和 Session 的区别？

**A**：Session 把用户状态存服务器（Redis/数据库），需要查一次。JWT 把状态编码在 token 里，服务器不用查就能知道用户是谁（无状态）。但 JWT 的缺点是签发后无法主动失效（除非引入黑名单），所以本项目用短 Access Token + Refresh Token 折中处理。

---

## 六、学习自检与问答实录

### 问题 1：为什么密码不能存明文？

因为数据库泄露时所有用户密码直接暴露。bcrypt 是单向哈希：能验证，不能倒推。即使攻击者拿到数据库，也只看到 `$2b$12$...` 这样的哈希值，解不出原始密码。

### 问题 2：JWT 的 Payload 任何人都能看到，那安全体现在哪？

**学生答**：不知道。

**解答**：JWT 的安全性不在"保密"，在"防篡改"。类比：你的身份证（Payload）是可以被任何人看到的，但上面的公安局钢印（Signature）没人能伪造。服务器用 `JWT_SECRET_KEY` 算一遍签名，和 token 里的签名比对——任何人改了 Payload（比如 `role: "customer"` 改成 `role: "admin"`），签名对不上，服务器直接拒绝。所以不要放密码、银行卡等敏感信息在 Payload 里。

### 问题 3：为什么还要查数据库？JWT 里不是已经有 user_id 了吗？

**学生答**：不知道。

**解答**：JWT 有效 ≠ 用户仍然有效。管理员可能在 token 签发后停用了这个用户——如果不查数据库，被停用的用户凭着一个还未过期的 token 继续访问系统。所以必须查数据库确认 `is_active=True`。

JWT 有效 ≠ 用户仍然有效。用户可能在签发 token 后被管理员停用、删除。所以必须查数据库确认 `is_active=True` 和用户还存在。