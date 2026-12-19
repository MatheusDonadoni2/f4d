object frmHistorico: TfrmHistorico
  Left = 0
  Top = 0
  Caption = 'Historico de calculos'
  ClientHeight = 300
  ClientWidth = 520
  Color = clBtnFace
  Font.Charset = DEFAULT_CHARSET
  Font.Color = clWindowText
  Font.Height = -12
  Font.Name = 'Segoe UI'
  Font.Style = []
  Position = poOwnerFormCenter
  OnShow = FormShow
  TextHeight = 15
  object lvwItens: TListView
    Left = 0
    Top = 0
    Width = 520
    Height = 259
    Align = alTop
    Columns = <
      item
        Caption = 'Data/hora'
        Width = 130
      end
      item
        Caption = 'Operacao'
        Width = 110
      end
      item
        Caption = 'Expressao'
        Width = 180
      end
      item
        Alignment = taRightJustify
        Caption = 'Resultado'
        Width = 90
      end>
    ReadOnly = True
    RowSelect = True
    TabOrder = 0
    ViewStyle = vsReport
    OnColumnClick = lvwItensColumnClick
  end
  object btnExportar: TButton
    Left = 12
    Top = 267
    Width = 100
    Height = 25
    Caption = 'Exportar...'
    TabOrder = 1
    OnClick = btnExportarClick
  end
  object btnFechar: TButton
    Left = 432
    Top = 267
    Width = 76
    Height = 25
    Cancel = True
    Caption = 'Fechar'
    ModalResult = 1
    TabOrder = 2
    OnClick = btnFecharClick
  end
  object dlgSalvar: TSaveDialog
    DefaultExt = 'csv'
    Filter = 'CSV|*.csv'
    Left = 224
    Top = 268
  end
end
