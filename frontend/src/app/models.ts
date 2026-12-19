// base models
export interface BasicItemReadModel {
    name: string,
    size: string, // may be empty
    price: number // price in euro
    deleted: boolean
    barcode: number,
    positionInList: number,
}

export interface BasicListReadModel {
    id: number,
    userId: number,
    name: string,
    maxItemCount: number
}

export interface BasicUserReadModel {
    id: number
    email: string
    nickname: string
    firstname: string
    lastname: string
    phone: string
    city: string
    role: "seller" | "internal" | "admin"
    tnc_accepted_at: Date
}

export interface BasicReceiptReadModel {
    id: number
    note: string
}

export interface BasicVoucherReadModel {
    id: number
    discount: number
}
// END base models



// public models
export interface PublicListWithItemsModel extends BasicListReadModel {
    items: BasicItemReadModel[]
}
// END public models



// internals models
export interface InternalListModel extends BasicListReadModel {
    itemCount: number
    importedCount: number
    returnedCount: number
    soldCount: number
}

export interface InternalListWithItemsModel extends BasicListReadModel {
    items: InternalItemWithReceiptModel[]
}

export interface InternalItemModel extends BasicItemReadModel {
    imported: boolean
    returned: boolean
}

export interface InternalListWithUserModel extends InternalListModel {
    user: BasicUserReadModel
}

export interface InternalItemWithListModel extends BasicItemReadModel {
    list: InternalListWithUserModel
}

export interface InternalItemWithReceiptModel extends InternalItemModel { // for detail list view
    receipt: BasicReceiptReadModel | null
}

export interface InternalItemWithListModel extends InternalItemModel { // for import
    list: InternalListWithUserModel
}

export interface InternalItemWithListAndReceiptModel extends InternalItemWithReceiptModel, InternalItemWithListModel { // for search

}

export interface InternalReceiptModelWithVouchersAndItems extends BasicReceiptReadModel { // for selling
    vouchers: BasicVoucherReadModel[]
    items: InternalItemWithListModel[]
}

export interface InternalUserWithListModel extends BasicUserReadModel { // for users
    lists: InternalListModel[]
}

// END internal models






// login requests
export interface LoginRequest {
    username: string,
    password: string
}
// END login requests



// login responses
export interface LoginResponse {
    token: string
}
// END login responses



// public requests
export interface PublicCreateItemRequest {
    name: string,
    size: string,
    price: number
}

export interface PublicRegisterRequest {
    firstname: string
    lastname: string
    phone: string
    city: string
    email: string
    password: string
    accept_tnc: boolean
}

export interface PublicModifyItemRequest {
    deleted: boolean
}

export interface PublicResetPasswordRequest {
    email: string
}

export interface PublicSetPasswordRequest {
    secret: string,
    password: string
}
// END public requests



// public responses
export interface PublicPrintListResponse {
    unauthenticatedUrl: string
}
export interface PublicRegisterResponse {
    nickname: string
}
// END public responses



// internal requests
export interface InternalImportItemRequest {
    barcode: number
}
export interface InternalUpdateReceiptNoteRequest {
    text: string
}
export interface InternalSellItemRequest {
    barcode: number
}
// END internal requests



// internal responses
export interface PublicPrintListResponse {
    unauthenticatedUrl: string
}
// END internal responses