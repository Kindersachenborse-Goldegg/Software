from fastapi import FastAPI, HTTPException, Depends, Header, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Annotated, Literal, Optional, List
from asyncio import sleep
import jwt
import random
from datetime import datetime
import hashlib

SECRET = "fdsjagsddrer213432t54fasd63"

def readHeader(authorization: Annotated[str, Header()]):
    return authorization

# Idee: 418 senden wenn zb register auf einem internal only system aufgerufen wird

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    response = await call_next(request)
    await sleep(0.25)
    return response

class LoginRequestModel(BaseModel):
    username: str
    password: str

class LoginResponseModel(BaseModel):
    token: str

class ResetPasswordModel(BaseModel):
    email: str

class SetPasswordModel(BaseModel):
    secret: str
    password: str

class RegisterModel(BaseModel):
    firstname: str
    lastname: str
    email: str
    phone: str
    city: str
    password: str
    accept_tnc: Literal[True]

class RegisterResponseModel(BaseModel):
    nickname: str

class UserModel(RegisterModel, RegisterResponseModel):
    id: int
    role: str
    tnc_accepted_at: datetime

class PublicItemModel(BaseModel):
    name: str
    size: Optional[str]
    price: int
    barcode: int
    deleted: bool
    positionInList: int

class ItemModel(PublicItemModel):
    imported: bool

class ListModel(BaseModel):
    id: int
    userId: int
    name: str
    maxItemCount: int
    items: List[ItemModel]

class UpdateItemModel(BaseModel):
    deleted: bool

class CreateItemModel(BaseModel):
    name: str
    price: int
    size: str

class PrintListResponse(BaseModel):
    unauthenticatedUrl: str

class ImportModel(BaseModel):
    barcode: int

class InternalPartialListModel(BaseModel):
    name: str
    id: int
    maxItemCount: int
    importedCount: int
    itemCount: int
    user: UserModel

class InternalListModel(BaseModel):
    itemCount: int
    importedCount: int
    returnedCount: int
    soldCount: int
    id: int
    userId: int
    name: str
    maxItemCount: int

class PartialReceiptModel(BaseModel):
    id: int
    note: str
    total: float

class InternalItemModel(BaseModel):
    name: str
    size: str | None
    price: int
    deleted: bool
    imported: bool
    barcode: int
    positionInList: int
    list: InternalPartialListModel
    receipt: PartialReceiptModel | None

class InternalItemWithReceiptModel(BaseModel):
    name: str
    size: str | None
    price: int
    deleted: bool
    imported: bool
    barcode: int
    positionInList: int
    receipt: PartialReceiptModel | None



class VoucherModel(BaseModel):
    id: int
    discount: float

class ReceiptModel(BaseModel):
    id: int
    note: str
    vouchers: List[VoucherModel]
    items: List[InternalItemModel]

class InternalUserWithListModel(UserModel):
    lists: list[InternalListModel]

class InternalListWithItemsModel(BaseModel):
    items: list[InternalItemWithReceiptModel]
    id: int
    userId: int
    name: str
    maxItemCount: int

def readToken(header: Annotated[str, Depends(readHeader)]) -> UserModel:
    userid = int(header.split(" ", maxsplit=1)[1])
    for user in users:
        if userid == user.id:
            return user

    raise HTTPException(status_code=401, detail="invalid token")

Token = Annotated[UserModel, Depends(readToken)]

@app.post("/api/login")
async def login(loginModel: LoginRequestModel) -> LoginResponseModel:
    for user in users:
        if user.email == loginModel.username and user.password == loginModel.password:
            return LoginResponseModel(token=str(user.id))

    raise HTTPException(
        status_code=401,
        detail="benutzername/passwort nicht korrekt"
    )

@app.post("/api/register")
async def register(model: RegisterModel) -> RegisterResponseModel:
    for user in users:
            if user.email == model.email:
                raise HTTPException(
                            status_code=409,
                            detail="Email bereits verwendet"
                        )

    if len(users) >= 2:
        if model.email == "voll":
            raise HTTPException(
                status_code=403,
                detail="keine Plätze verfügbar"
            )

    users.append(UserModel(id=len(users), nickname="Traube", email=model.email, password=model.password, firstname=model.firstname, lastname=model.lastname, phone=model.phone, city=model.city, accept_tnc=model.accept_tnc, role="seller", tnc_accepted_at=datetime.now()))

    return RegisterResponseModel(nickname="nick_" + model.email)

@app.post("/api/reset-password")
async def reset_password(model: ResetPasswordModel) -> str:
    # die richtige url lautet: <frontend>/public/set-password?sec=<secret>

    for user in users:
        if user.email == model.email:
            encoded = jwt.encode({"userId": user.id}, SECRET, algorithm="HS256")
            print(f"https://noah.taube.unser.dns64.de/public/set-password?sec={encoded}")
    return "OK"

@app.post("/api/set-password")
async def set_password(model: SetPasswordModel) -> str:
    try:
        payload = jwt.decode(model.secret, SECRET, algorithms=["HS256"])
        userId = payload["userId"]
        for user in users:
            if user.id == userId:
                user.password = model.password
                return "OK"
    except:
        pass

    raise HTTPException(
        status_code=404,
        detail="secret nicht gefunden"
    )

users = [
    UserModel(id=0, nickname="Birne", firstname="Noah", lastname="Rottermanner", email="user", phone="1245789", city="Goldegg", password="user", accept_tnc=True, role="seller", tnc_accepted_at=datetime.now()),
    UserModel(id=1, nickname="", firstname="Admin", lastname="A", email="internal", phone="1245789", city="Goldegg", password="internal", accept_tnc=True, role="internal", tnc_accepted_at=datetime.now())
]

lists = [ListModel(id=0, userId=0, name="Apfel 1", maxItemCount=60, items=[]),
        ListModel(id=1, userId=0, name="Apfel 2", maxItemCount=3, items=[
            ItemModel(name="T-Shirt", size="Umstand", price=5, barcode=1234567891231, positionInList=6, deleted=False, imported=False),
            ItemModel(name="Hose", size="30/32", price=5, barcode=1234567891248, positionInList=2, deleted=False, imported=False),
            ItemModel(name="T-Shirt", size=None, price=5, barcode=1234567891255, positionInList=3, deleted=False, imported=False),
            ItemModel(name="T-Shirt", size=None, price=5, barcode=9991234567891200, positionInList=4, deleted=True, imported=False),
            ItemModel(name="T-Shirt", size=None, price=5, barcode=1234567891262, positionInList=5, deleted=False, imported=False),
            ItemModel(name="First", size=None, price=5, barcode=1234567891279, positionInList=1, deleted=False, imported=False),
            ItemModel(name="T-Shirt", size=None, price=5, barcode=1234567891286, positionInList=7, deleted=False, imported=False),
            ItemModel(name="T-Shirt", size=None, price=500, barcode=1234567891293, positionInList=8, deleted=False, imported=False),
            ItemModel(name="Buch 'Die Zauberfee'", size="Taschenbuch", price=5, barcode=1234567891224, positionInList=9, deleted=False, imported=False),
            ItemModel(name="T-Shirt", size=None, price=5, barcode=1234567891217, positionInList=10, deleted=True, imported=False),
        ]),
        ListModel(id=2, userId=0, name="Schneewittchen 3", maxItemCount=1, items=[
            ItemModel(name="T-Shirt", size="S", price=5, barcode=1234567891200, positionInList=1, deleted=False, imported=False)
        ])]

def _to_internal_item(item: ItemModel) -> InternalItemModel:
    list = None
    for l in lists:
        total = 0
        imported = 0
        for i in l.items:
            if i.barcode == item.barcode:
                list = l

            if i.imported:
                imported += 1
            if not i.deleted:
                total += 1

        if list is not None:
            break
    if list is None:
        raise ValueError("item in no list")

    user = None
    for u in users:
        if u.id == list.userId:
            user = u

    if user is None:
        raise ValueError("user not found")

    partialList = InternalPartialListModel(name=list.name, id=list.id, maxItemCount=list.maxItemCount, importedCount=imported, itemCount=total, user=user)

    receipt = None
    for r in receipts:
        for i in r.items:
            if i.barcode == item.barcode:
                receipt = r
                break

    partialReceipt = None
    if receipt is not None:
        total = 0.0
        for i in receipt.items:
            total += item.price

        for v in receipt.vouchers:
            total -= v.discount
        partialReceipt = PartialReceiptModel(id=receipt.id, note=receipt.note, total=total)
    
    return InternalItemModel(**item.model_dump(), list=partialList, receipt=partialReceipt)

def _to_internal_list(list: ListModel) -> InternalListModel:
    importedCount = 0
    itemCount = 0
    soldCount = 0
    returnedCount = 0
    for item in list.items:
        if item.deleted:
            continue
        itemCount += 1

        if item.imported:
            importedCount += 1

        for r in receipts:
            for i in r.items:
                if i.barcode == item.barcode:
                    soldCount += 1
                    break
            else:
                continue
            break

    return InternalListModel(id=list.id, userId=list.userId, name=list.name, maxItemCount=list.maxItemCount, itemCount=itemCount, importedCount=importedCount, returnedCount=returnedCount, soldCount=soldCount)

def _to_internal_user(user: UserModel) -> InternalUserWithListModel:
    retl = []
    for list in lists:
        if list.userId == user.id:
            retl.append(_to_internal_list(list))
    return InternalUserWithListModel(**user.model_dump(), lists=retl)

@app.get("/api/list")
async def get_my_lists(user: Token) -> List[ListModel]:
    if user.role != "seller":
        raise HTTPException(
                    status_code=418,
                    detail="Huh???"
                )
    return [x for x in lists if x.userId == user.id]

@app.post("/api/list")
async def create_new_list(user: Token) -> List[ListModel]:
    if len(lists) >= 15:
        raise HTTPException(
            status_code=403,
            detail="Leider kein Platz mehr frei :("
        )

    countwithname = 0
    for list in lists:
        if list.userId == user.id and list.name.startswith(user.nickname):
            countwithname += 1

    if countwithname == 0:
        countwithname = ""

    lists.append(ListModel(id=len(lists), userId=user.id, name=f"{user.nickname} {countwithname}", maxItemCount=60, items=[]))
    
    return [x for x in lists if x.userId == user.id]

@app.post("/api/item/{id:int}")
async def updateItem(id: int, dto: UpdateItemModel, user: Token) -> ListModel:
    for list in lists:
        if list.userId != user.id:
            continue

        for item in list.items:
            if item.barcode == id:
                item.deleted = dto.deleted

                return list

@app.post("/api/list/{id:int}")
async def updateList(id: int, dto: CreateItemModel, user: Token) -> ListModel:
    for list in lists:
        if list.userId != user.id or list.id != id:
            continue

        list.items.append(ItemModel(name=dto.name, size=None if dto.size == "" else dto.size, price=dto.price, barcode=random.randint(int(1e13),int(1e14-1)), positionInList=len(list.items) + 1, deleted=False, imported=False))

        return list


@app.post("/api/list/{id:int}/print")
async def printList(id: int, user: Token) -> PrintListResponse:
    for list in lists:
        if list.userId != user.id or list.id != id:
            continue

        url = f"/api/list/{id}/print/{hashlib.sha256(f'{SECRET}{list.id}'.encode()).hexdigest()}"

        return PrintListResponse(unauthenticatedUrl=url)

@app.get("/api/list/{id:int}/print/{secret:str}")
async def printList(id: int, secret: str) -> None:
    for list in lists:
        if list.id != id or secret != hashlib.sha256(f'{SECRET}{list.id}'.encode()).hexdigest():
            continue

        return str(list)

    raise HTTPException(
        status_code=403,
        detail="invalid secret"
    )

@app.get("/api/me")
async def getCurrentUser(user: Token) -> UserModel:
    return user

@app.post("/api/internal/import")
async def importItem(model: ImportModel, response: Response) -> InternalItemModel:
    for list in lists:
        for item in list.items:
            if item.barcode == model.barcode:
                if item.imported:
                    response.status_code = 306
                if item.deleted:
                    response.status_code = 410

                if not item.imported and not item.deleted:
                    item.imported = True

                return _to_internal_item(item)

    raise HTTPException(
            status_code=404,
            detail="Artikel nicht gefunden"
        )
                

@app.get("/api/internal/search")
async def searchItem(query: str) -> List[InternalItemModel]:
    res = []
    for list in lists:
        for item in list.items:
            if item.name.lower().startswith(query.lower()):
                res.append(_to_internal_item(item))
                continue

            if item.size and item.size.lower().startswith(query.lower()):
                res.append(_to_internal_item(item))
                continue

            if str(item.barcode).lower().startswith(query.lower()):
                res.append(_to_internal_item(item))
                continue
    return res

receipts: List[ReceiptModel] = []

@app.post("/api/internal/receipt")
async def createNewReceipt() -> ReceiptModel:
    receipt = ReceiptModel(id=len(receipts), note="", vouchers=[], items=[])
    receipts.append(receipt)
    return receipt

@app.post("/api/internal/receipt/{id}")
async def sellItem(id: int, body: ImportModel) -> ReceiptModel:
    receipt = [r for r in receipts if r.id == id]
    if not receipt:
        raise HTTPException(status_code=501, detail="receipt not found")

    receipt = receipt[0]

    for r in receipts:
        for i in r.items:
            if i.barcode == body.barcode:
                raise HTTPException(status_code=306, detail="item already sold")

    for l in lists:
        for i in l.items:
            if i.barcode == body.barcode:
                if not i.imported:
                    raise HTTPException(status_code=410, detail="item not imported")

                receipt.items.append(_to_internal_item(i))
                return receipt

    raise HTTPException(status_code=404, detail="item not found")

@app.delete("/api/internal/receipt/{id}/{barcode}")
async def sellItem(id: int, barcode: int) -> ReceiptModel:
    receipt = [r for r in receipts if r.id == id]
    if not receipt:
        raise HTTPException(status_code=501, detail="receipt not found")

    receipt = receipt[0]

    item = None
    for i in receipt.items:
        if i.barcode == barcode:
            item = i
    if item is not None:
        receipt.items.remove(item)
        return receipt

    raise HTTPException(status_code=410, detail="item not found in this receipt")

@app.get("/api/internal/receipt/{id}")
async def getReceipt(id: int) -> ReceiptModel:
    receipt = [r for r in receipts if r.id == id]
    if not receipt:
        raise HTTPException(status_code=501, detail="receipt not found")

    return receipt[0]

@app.get("/api/internal/sellers")
async def getUsers() -> List[InternalUserWithListModel]:
    r = []
    for user in users:
        if user.role != "seller":
            continue
        r.append(_to_internal_user(user))

    return r

@app.get("/api/internal/list/{id:int}")
async def getList(id: int) -> InternalListWithItemsModel:
    for list in lists:
        if list.id == id:
            items = []
            for item in list.items:
                items.append(InternalItemWithReceiptModel(**_to_internal_item(item).model_dump()))
            return InternalListWithItemsModel(id=id, userId=list.userId, name=list.name, maxItemCount=list.maxItemCount, items=items)

@app.post("/api/internal/item/{id:int}")
async def setDeletionState(id: int, dto: UpdateItemModel) -> InternalListWithItemsModel:
    for list in lists:
        items = []
        found = False
        for item in list.items:
            if item.barcode == id:
                item.deleted = dto.deleted
                found = True
            items.append(InternalItemWithReceiptModel(**_to_internal_item(item).model_dump()))

        if found:
            return InternalListWithItemsModel(id=id, userId=list.userId, name=list.name, maxItemCount=list.maxItemCount, items=items)

# TODO implement /api/internal/receipt/{id}/print and corresponding unauthenticatedUrl just like list print