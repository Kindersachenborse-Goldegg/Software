import ts from "typescript";

const filePath = "./src/app/models.ts";
const program = ts.createProgram([filePath], {});
const checker = program.getTypeChecker();
const sourceFile = program.getSourceFile(filePath)!;

const typeMap: { [index: string]: string } = {
    'string': 'str',
    'number': 'int',
    'boolean': 'bool',
    'Date': 'datetime.datetime',
}

const interfaceToClass = (int: { name: string, members: { [index: string]: { type: 'array', elements: string } | { type: 'literal', elements: string[] } | { type: string } } }) => {
    let content = `
class ${int.name}(CamelModel):\n`

    for (const [name, value] of Object.entries(int.members)) {
        let type = value.type;
        if (value.type === "array" && "elements" in value) {
            type = `list[${value.elements}]`
        }
        if (value.type === "literal" && "elements" in value) {
            type = `Literal[${value.elements.join(", ")}]`
        }
        content += `    ${name}: ${type}\n`
    }

    return content;
}

const parseType = (jsType: string) => {
    const t = typeMap[jsType];
    if (t) return t;
    return jsType;
}

const parseInterface = (statement: ts.InterfaceDeclaration) => {
    const interfaceType = checker.getTypeAtLocation(statement);

    const members: { [index: string]: { type: 'array', elements: string } | { type: 'literal', elements: string[] } | { type: string } } = {}

    interfaceType.getProperties().forEach((symbol) => {
        const memberType = checker.getTypeOfSymbolAtLocation(symbol, statement);
        if (checker.isArrayType(memberType)) {
            members[symbol.getName()] = {
                type: "array",
                elements: parseType(checker.typeToString(checker.getTypeArguments(memberType as ts.TypeReference)[0]))
            }
        } else if ((memberType.flags & ts.TypeFlags.Boolean) == 0 && memberType.isUnion()) {
            members[symbol.getName()] = {
                type: "literal",
                elements: memberType.types.map(m => parseType(checker.typeToString(m)))
            }
        }
        else {
            members[symbol.getName()] = {
                type: parseType(checker.typeToString(memberType))
            }
        }
    });

    return {
        name: statement.name.text,
        members,
    };
};

const interfaces = sourceFile.statements.filter(ts.isInterfaceDeclaration);

const classes = interfaces.map(interf => {
    return interfaceToClass(parseInterface(interf));
})

classes.forEach(c => {
    //console.log(c)
})


const filePath2 = "./src/app/services/public-list-serivce.ts";
const program2 = ts.createProgram([filePath2], {});
const checker2 = program2.getTypeChecker();
const sourceFile2 = program2.getSourceFile(filePath2)!;

const class2 = sourceFile2.statements.filter(ts.isClassDeclaration)[0]!

const parseStatements = (statements: ts.NodeArray<ts.Statement>) => {
    statements.forEach(statement => {
        switch (statement.kind) {
            case ts.SyntaxKind.VariableStatement: {
                const variable = statement as ts.VariableStatement;
                console.log(variable.declarationList.declarations)
                break;
            }

            case ts.SyntaxKind.ExpressionStatement: {
                const expression = statement as ts.ExpressionStatement;

                break;
            }

            default:
                break;
        }
    })
}

class2.members.forEach((member: ts.ClassElement) => {
    if (member.kind !== ts.SyntaxKind.MethodDeclaration && member.kind !== ts.SyntaxKind.Constructor) {
        return;
    }

    switch (member.kind) {
        case ts.SyntaxKind.MethodDeclaration: {
            const method = member as ts.MethodDeclaration

            console.log(method.name.getText(), parseStatements(method.body!.statements))
            break;
        }

        case ts.SyntaxKind.Constructor: {
            const ctor = member as ts.ConstructorDeclaration

            console.log("ctor", parseStatements(ctor.body!.statements))
            break;
        }

        default:
            break;
    }

})
