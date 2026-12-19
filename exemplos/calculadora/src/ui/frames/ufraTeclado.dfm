object fraTeclado: TfraTeclado
  Left = 0
  Top = 0
  Width = 396
  Height = 216
  TabOrder = 0
  object gridTeclas: TGridPanel
    Left = 0
    Top = 0
    Width = 396
    Height = 216
    Align = alClient
    ColumnCollection = <
      item
        Value = 33.333333333333330000
      end
      item
        Value = 33.333333333333330000
      end
      item
        Value = 33.333333333333330000
      end>
    ControlCollection = <
      item
        Column = 0
        Control = btn7
        Row = 0
      end
      item
        Column = 1
        Control = btn8
        Row = 0
      end
      item
        Column = 2
        Control = btn9
        Row = 0
      end>
    RowCollection = <
      item
        Value = 25.000000000000000000
      end
      item
        Value = 25.000000000000000000
      end
      item
        Value = 25.000000000000000000
      end
      item
        Value = 25.000000000000000000
      end>
    TabOrder = 0
    object btn7: TButton
      Left = 1
      Top = 1
      Width = 131
      Height = 53
      Align = alClient
      Caption = '7'
      TabOrder = 0
      OnClick = TeclaClick
    end
    object btn8: TButton
      Left = 132
      Top = 1
      Width = 131
      Height = 53
      Align = alClient
      Caption = '8'
      TabOrder = 1
      OnClick = TeclaClick
    end
    object btn9: TButton
      Left = 263
      Top = 1
      Width = 132
      Height = 53
      Align = alClient
      Caption = '9'
      TabOrder = 2
      OnClick = TeclaClick
    end
  end
end
