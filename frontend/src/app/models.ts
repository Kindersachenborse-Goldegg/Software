// LIST
export interface ListModel {
    id: number,
    userId: number,
    name: string,
    maxItemCount: number,
    items: PublicItemModel[]
}

export interface PrintListModel {
    unauthenticatedUrl: string
}


// ITEM
export interface PublicItemModel {
    name: string,
    size: string, // may be empty
    price: number // price in euro
    deleted: boolean
    barcode: number,
    positionInList: number,
}

export interface CreateItemModel {
    name: string,
    size: string,
    price: number
}

export interface ModifyItemModel {
    deleted: boolean
}

export interface ImportItemModel {
    barcode: number
}

export interface InternalItemModel {
    name: string
    size: string // or empty
    price: number
    deleted: boolean
    imported: boolean
    barcode: number
    positionInList: number
    receipt: {
        id: number,
        note: string,
        total: number
    } | null,
    list: {
        name: string,
        id: number,
        itemCount: number,
        importedCount: number,
        maxItemCount: number,
        user: UserRead
    }
}

// SELL
export interface UpdateReceiptNoteModel {
    text: string
}

export interface SellItemModel {
    barcode: string
}

export interface ReceiptVoucherModel {
    id: number
    code: string
    discount: number
}

export interface ReceiptModel {
    id: number
    note: string
    vouchers: ReceiptVoucherModel[]
    items: InternalItemModel[]
}

// AUTH
export interface LoginModel {
    username: string,
    password: string
}

export interface TokenResponseModel {
    token: string
}

export interface UserRead {
    id: number
    email: string
    nickname: string
    firstname: string
    lastname: string
    phone: string
    city: string
    role: "seller" | "internal"
    tnc_accepted_at: Date
}

// USER
export interface ResetPasswordRequestModel {
    email: string
}

export interface ResetPasswordModel {
    secret: string,
    password: string
}

export interface RegisterModel {
    firstname: string
    lastname: string
    phone: string
    city: string
    email: string
    password: string
    accept_tnc: boolean
}

export interface RegisterResponseModel {
    nickname: string
}